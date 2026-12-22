"use strict";
const $ = (id) => document.getElementById(id);
const form = $("studentForm");
// Opened as a file or from Live Server? Then call FastAPI on port 8000.
const API = location.protocol === "file:" || ["5500", "5501"].includes(location.port) ? " https://fastapi-and-postgresql-l4k6.onrender.com" : "";
const state = { page: 1, total: 0, editing: null, deleting: null, viewing: null, request: 0 };

const esc = (v) => String(v).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const grade = (m) => m >= 90 ? "A+" : m >= 80 ? "A" : m >= 70 ? "B" : m >= 60 ? "C" : "F";
const seal = (m) => `<span class="seal ${m >= 80 ? "top" : m < 60 ? "fail" : ""}">${grade(m)}</span>`;

async function api(path, method = "GET", body) {
  let res;
  try {
    res = await fetch(API + path, { method, headers: body && { "Content-Type": "application/json" }, body: body && JSON.stringify(body) });
  } catch {
    throw new Error("Can't reach the server. Check that FastAPI is running.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const d = data?.detail;
    throw new Error(Array.isArray(d) ? d.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join(", ") : d || `Request failed (${res.status})`);
  }
  return data;
}

function toast(message) {
  const t = $("toast");
  t.textContent = message;
  t.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.remove("show"), 3000);
}

async function load() {
  const request = ++state.request;
  const limit = Number($("limit").value);
  const params = new URLSearchParams({ page: state.page, limit, order: $("order").value });
  if ($("sort").value) params.set("sort_by", $("sort").value);
  if ($("course").value.trim()) params.set("course", $("course").value.trim());
  $("state").textContent = "Loading students…";
  try {
    const data = await api(`/students?${params}`);
    if (request !== state.request) return; // a newer search has started
    const pages = Math.max(1, Math.ceil(data.total_student / limit));
    if (state.page > pages) { state.page = pages; return load(); }
    state.total = data.total_student;
    state.students = data.students;
    $("rows").innerHTML = data.students.map((s, i) => `
      <tr>
        <td data-label="Student"><div><b>${esc(s.name)}</b><span class="sub">${esc(s.id)}, ${esc(s.email)}</span></div></td>
        <td data-label="Course">${esc(s.course)}</td>
        <td data-label="Age">${s.age}</td>
        <td data-label="Marks"><div>${s.marks}<meter min="0" max="100" value="${s.marks}"></meter></div></td>
        <td data-label="Grade">${seal(s.marks)}</td>
        <td><div><button class="btn" data-act="view" data-i="${i}">View</button><button class="btn" data-act="edit" data-i="${i}">Edit</button><button class="btn danger" data-act="del" data-i="${i}">Delete</button></div></td>
      </tr>`).join("");
    $("state").textContent = data.students.length ? "" : "No students found. Reset the filters or add a student.";
    $("pageInfo").textContent = `Page ${state.page} of ${pages} (${state.total} students)`;
    $("prev").disabled = state.page <= 1;
    $("next").disabled = state.page >= pages;
  } catch (err) {
    if (request !== state.request) return;
    $("rows").innerHTML = "";
    $("state").innerHTML = `${esc(err.message)}<br><button class="btn" data-retry>Try again</button>`;
    $("pageInfo").textContent = "";
    $("prev").disabled = $("next").disabled = true;
  }
}

async function loadStats() {
  try {
    let all = [], page = 1, data;
    do {
      data = await api(`/students?limit=100&page=${page++}`);
      all = all.concat(data.students);
    } while (data.students.length && all.length < data.total_student);
    const courses = [...new Map(all.map((s) => [s.course.toLowerCase(), s.course])).values()];
    const top = all.reduce((a, b) => (!a || b.marks > a.marks ? b : a), null);
    $("sTotal").textContent = all.length;
    $("sAvg").textContent = all.length ? (all.reduce((n, s) => n + s.marks, 0) / all.length).toFixed(1) : "–";
    $("sTop").textContent = top ? top.name : "–";
    $("sCourses").textContent = courses.length;
    $("courses").innerHTML = courses.map((c) => `<option value="${esc(c)}">`).join("");
  } catch {
    ["sTotal", "sAvg", "sTop", "sCourses"].forEach((id) => ($(id).textContent = "–"));
  }
}

const refresh = () => Promise.all([load(), loadStats()]);
const restart = () => { state.page = 1; load(); };

function openForm(student) {
  state.editing = student || null;
  form.reset();
  $("formError").textContent = "";
  $("formTitle").textContent = student ? "Edit student" : "Add student";
  form.elements.id.readOnly = !!student;
  if (student) for (const key of ["id", "name", "email", "course", "age", "marks"]) form.elements[key].value = student[key];
  $("formDlg").showModal();
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!form.reportValidity()) return;
  const data = Object.fromEntries(new FormData(form));
  for (const key in data) data[key] = data[key].trim();
  data.age = Number(data.age);
  data.marks = Number(data.marks);
  const old = state.editing;
  $("saveBtn").disabled = true;
  $("formError").textContent = "";
  try {
    if (old) {
      const changes = Object.fromEntries(Object.entries(data).filter(([k, v]) => k !== "id" && v !== old[k]));
      await api(`/UpdateStudent/${encodeURIComponent(old.id)}`, "PUT", changes);
    } else {
      await api("/CreateStudent", "POST", data);
    }
    $("formDlg").close();
    toast(old ? "Student saved" : "Student added");
    refresh();
  } catch (err) {
    $("formError").textContent = err.message;
  } finally {
    $("saveBtn").disabled = false;
  }
});

function openView(s) {
  state.viewing = s;
  $("viewBody").innerHTML = `${seal(s.marks)}<h2>${esc(s.name)}</h2>
    <p>ID: ${esc(s.id)}<br>Email: ${esc(s.email)}<br>Course: ${esc(s.course)}<br>Age: ${s.age}<br>Marks: ${s.marks} out of 100</p>`;
  $("viewDlg").showModal();
}

$("rows").addEventListener("click", (e) => {
  const button = e.target.closest("[data-act]");
  if (!button) return;
  const s = state.students[button.dataset.i];
  if (button.dataset.act === "view") openView(s);
  else if (button.dataset.act === "edit") openForm(s);
  else {
    state.deleting = s;
    $("delText").textContent = `${s.name} (${s.id}) will be removed permanently.`;
    $("delError").textContent = "";
    $("delDlg").showModal();
  }
});

$("delBtn").onclick = async () => {
  $("delBtn").disabled = true;
  try {
    await api(`/DeleteStudent/${encodeURIComponent(state.deleting.id)}`, "DELETE");
    $("delDlg").close();
    toast("Student deleted");
    refresh();
  } catch (err) {
    $("delError").textContent = err.message;
  } finally {
    $("delBtn").disabled = false;
  }
};

$("findForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = $("findId").value.trim();
  if (!id) return;
  try {
    openView(await api(`/student/${encodeURIComponent(id)}`));
  } catch (err) {
    toast(err.message);
  }
});

$("addBtn").onclick = () => openForm();
$("viewEdit").onclick = () => { $("viewDlg").close(); openForm(state.viewing); };
document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => b.closest("dialog").close()));
["sort", "order", "limit"].forEach((id) => ($(id).onchange = restart));
let typing;
$("course").oninput = () => { clearTimeout(typing); typing = setTimeout(restart, 350); };
$("reset").onclick = () => {
  ["findId", "course", "sort"].forEach((id) => ($(id).value = ""));
  $("order").value = "asc";
  $("limit").value = "5";
  restart();
};
$("prev").onclick = () => { state.page--; load(); };
$("next").onclick = () => { state.page++; load(); };
$("state").onclick = (e) => { if (e.target.closest("[data-retry]")) refresh(); };

refresh();
