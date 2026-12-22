# Part 1: Load DATABASE_URL from the .env file
import os
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

# Part 2: Create the engine (connection to PostgreSQL)
from sqlalchemy import create_engine, text, Column, Integer, String

engine = create_engine(DATABASE_URL)
with engine.connect() as conn:
    version = conn.execute(text("SELECT version()")).scalar()
    print(f"Connected to {version.split(",")[0]}")



# Part 3: Create Session and Base
from sqlalchemy.orm import DeclarativeBase,sessionmaker

SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass 

#Part 4: Create the StudentDB table
class StudentDB(Base):
    __tablename__ = "student_records"
    id      = Column(String, primary_key=True)
    name    = Column(String(50), nullable=False)
    age     = Column(Integer, nullable=False)
    course  = Column(String(50), nullable=False)
    marks   = Column(Integer, nullable=False)
    email   = Column(String, unique=True, nullable=False)

# Bind = Engine -> every Session travels to this road 
Base.metadata.create_all(bind=engine)
print("Table Readyy.....")    


# Part 5: Pydantic Schemas for input (StudentCreate, StudentUpdate)
from pydantic import BaseModel, Field, EmailStr, field_validator, computed_field, ConfigDict
from fastapi import  HTTPException,Query

#StudentCreate
class StudentCreate(BaseModel): #Pydantic Model
    id      : str   = Field(..., examples=["S001"])
    name    : str   = Field(..., min_length=2, max_length=50)
    age     : int   = Field(..., gt = 0, lt = 100)
    course  : str   = Field(..., max_length = 50)
    marks   : int   = Field(..., ge = 0, le = 100)
    email   : EmailStr 

    @field_validator("name")
    @classmethod
    def check_name(cls,value):
        if not value.replace(" ", "").isalpha():
            raise ValueError("Name Must Contain Only Letters and Spaces")

        return value.title()

#StudentUpdate
class StudentUpdate(BaseModel): #Pydantic Model
        name    : str | None  = Field(None, min_length=2, max_length=50)
        age     : int | None  = Field(None, gt = 0, lt = 100)
        course  : str | None  = Field(None, max_length = 50)
        marks   : int | None  = Field(None, ge = 0, le = 100)
        email   : EmailStr | None  = None
    
        @field_validator("name")
        @classmethod
        def check_name(cls, value):
            if value is None:
                return value
            if not value.replace(" ", "").isalpha():
                raise ValueError("Name Must Contain Only Letters and Spaces")

            return value.title() 

# Part 6: Pydantic Schemas for output (StudentResponse, StudentPage, Message)
# from attributes= True lets Pydantic read student.marks (an Object) not only student["marks"]
class StudentResponse(StudentCreate):

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property

    def grade(self) -> str:
        if self.marks >= 90:
            return "A+"  
        elif self.marks >= 80:
            return "A"
        elif self.marks >= 70:
            return "B"
        elif self.marks >= 60:
            return "C"
        else:
            return "F"



# Part 7: get_db() - One Session per request
#Opens a session, give it to the endpoint, always closes it, replace load_data/save_data

#Opens a session, pauses at yield while the endpoint doest its work and once the endpoint completed it's work the session will be closed. 

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Part 8: Create the FastAPI app
from fastapi import FastAPI, Path, Depends
from sqlalchemy.orm import Session
app = FastAPI()

# Let the UI call the API when it runs on another address (development only)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/ui/")

# Serve the UI at http://127.0.0.1:8000/ui/ (same origin, so no CORS needed)
from fastapi.staticfiles import StaticFiles
app.mount("/ui", StaticFiles(directory=os.path.join(os.path.dirname(os.path.abspath(__file__)), "static"), html=True), name="ui")


# Part 9: Get one student
# Depends(get_db) means: "Before running this endpoint, run the get_db() function and give me what it returns. "

@app.get("/student/{student_id}" , response_model=StudentResponse)
def get_student(
    student_id : str = Path(..., description = "Enter student id "),
    db : Session = Depends(get_db)
): 
    student = db.get(StudentDB, student_id) # SELECT FROM WHERE id = "S001"
    if student is None:
        raise HTTPException(status_code = 404, detail = f"Student with the Id '{student_id} Not Found!'")

    return student

# Part 10: Post - Create a Student 
from sqlalchemy.exc import IntegrityError
@app.post("/CreateStudent", response_model=StudentResponse, status_code = 201)
def create_student(student : StudentCreate,
                    db : Session = Depends(get_db)
):

        if db.get(StudentDB, student.id):
            raise HTTPException(
                status_code = 400,
                detail = f"Student with Id '{student.id}' already exists!")
        
        new_student = StudentDB(**student.model_dump())
        db.add(new_student)

        try:
            db.commit()
        except IntegrityError:
            db.rollback() # Cancels everything the session did since the last commit
            raise HTTPException(status_code = 400, detail = f"Email {student.email} is already used by another student")

        db.refresh(new_student)
        return new_student

# Part 11: PUT - update a student 
@app.put("/UpdateStudent/{student_id}", response_model=StudentResponse)
def update_student( 
    student_update : StudentUpdate,
    student_id : str = Path(..., description = "Enter your Id " ),
    
    db: Session = Depends(get_db)
    ):
    student = db.get(StudentDB, student_id)
    if student is None :
        raise HTTPException(status_code = 404, detail = f"Student with id '{student_id}' doesn't exists !" )

    
    changes = student_update.model_dump(exclude_unset=True) #Only field Sent

    for key, value in changes.items():
        setattr(student, key, value) 

    try:
        db.commit()
    except IntegrityError:
        db.rollback() # Cancels everything the session did since the last commit
        raise HTTPException(status_code = 400, detail = f"Email {student_update.email} is already used by another student")
    
    db.refresh(student)
    return student


# Part 12: DELETE - remove a student

@app.delete('/DeleteStudent/{student_id}')
def delete_student(student_id : str =  Path(..., description = "Enter your Id " ),
db: Session = Depends(get_db)
):
     
    student = db.get(StudentDB, student_id)
    if student is None:
        raise HTTPException(status_code = 404, detail = f"Student with id '{student_id}' not Found!")

    db.delete(student)
    db.commit() 
    return {"Message": f"Student With '{student_id}' Deleted Successfully"}
    

# Part 13: Get all student (filter + sort + paginate) 
from sqlalchemy import func
SORT_FIELDS = ['marks', 'age', 'name']
SORT_ORDER = ['asc','desc']

@app.get('/students')
def get_all(
    course : str | None = Query(None, description = "Show only students in this course ", examples = ["Python"]),

    sort_by : str | None = Query(None, description = "Sort by marks, age or name"),

    order : str =  Query('asc', description = 'asc or desc', examples = ['desc']),

    page : int  = Query(1, ge=1, description = "Which page you want (start from 1)"),

    limit : int = Query(2, ge=1, le=100, description = "How many students on one page (1 to 100)"),

    db : Session = Depends(get_db)
):

    if sort_by is not None and sort_by not in SORT_FIELDS:
        raise HTTPException(status_code = 400, detail = f"Invalid sort_by '{sort_by}', Choose from {SORT_FIELDS}" )
        
    if order not in SORT_ORDER:
        raise HTTPException(status_code = 400, detail = f"Invalid sort_by '{order}', Choose from {SORT_ORDER}" )

    query = db.query(StudentDB)# SELECT * FROM student_records

    if course:
        query = query.filter(func.lower(StudentDB.course) == course.lower()) #WHERE -> SELECT * FROM student_records WHERE course == "Python"

    total_student = query.count()

    if sort_by:
        column = getattr(StudentDB, sort_by) #marks -> StudentDB.marks 
        if order == 'desc':
            query = query.order_by(column.desc())
        else:
            query = query.order_by(column.asc())

    else:
        query = query.order_by(StudentDB.id) #Fixed Order, so pages never repeat a student

    
    start = (page-1) * limit # page=2, limit=2 -> start = 2
    students = query.offset(start).limit(limit).all()

    return {
        "Page" : page,
        "limit" : limit,
        "total_student" : total_student,
        "students" : students
    } 





