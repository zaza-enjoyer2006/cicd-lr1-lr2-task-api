const form = document.querySelector("#task-form");
const title = document.querySelector("#title");
const done = document.querySelector("#done");
const save = document.querySelector("#save");
const cancel = document.querySelector("#cancel");
const status = document.querySelector("#status");
const list = document.querySelector("#tasks");

let editingId = null;
let busy = false;

async function request(suffix = "", options = {}) {
  const response = await fetch("/api/tasks" + suffix, options);
  if (!response.ok) {
    throw new Error(response.status === 404 ? "Завдання вже видалено." : "Помилка API (" + response.status + ").");
  }
  return response.status === 204 ? null : response.json();
}

function message(text, error = false) {
  status.textContent = text;
  status.classList.toggle("error", error);
}

function setEditing(task = null) {
  editingId = task?.id ?? null;
  title.value = task?.title ?? "";
  done.checked = task?.done ?? false;
  save.textContent = task ? "Зберегти" : "Додати";
  cancel.hidden = !task;
  title.focus();
}

function itemButton(label, titleText, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.setAttribute("aria-label", label + " " + titleText);
  button.addEventListener("click", onClick);
  return button;
}

async function refresh() {
  const tasks = await request();
  list.replaceChildren(...tasks.map(task => {
    const item = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = task.title;
    label.classList.toggle("complete", task.done);
    const edit = itemButton("Редагувати", task.title, () => setEditing(task));
    const remove = itemButton("Видалити", task.title, () => operate(async () => {
      await request("/" + task.id, {method: "DELETE"});
      if (editingId === task.id) setEditing();
      await refresh();
      message("Завдання видалено.");
    }));
    item.append(label, edit, remove);
    return item;
  }));
  return tasks.length;
}

async function operate(action) {
  if (busy) return;
  busy = true;
  form.inert = true;
  list.inert = true;
  try {
    await action();
  } catch (error) {
    message(error.message, true);
  } finally {
    busy = false;
    form.inert = false;
    list.inert = false;
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  const value = title.value.trim();
  if (!value) {
    message("Введіть назву завдання.", true);
    return;
  }
  operate(async () => {
    const id = editingId;
    await request(id === null ? "" : "/" + id, {
      method: id === null ? "POST" : "PUT",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({title: value, done: done.checked}),
    });
    setEditing();
    await refresh();
    message(id === null ? "Завдання додано." : "Зміни збережено.");
  });
});
cancel.addEventListener("click", () => setEditing());
operate(async () => { if (!(await refresh())) message("Список порожній."); });
