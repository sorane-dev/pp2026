const title = document.getElementById("章を選ぶ");
const list = title?.nextElementSibling;
const chapters = [...(list?.querySelectorAll("a") ?? [])].map(link => ({
  link,
  heading: document.getElementById(decodeURIComponent(link.hash.slice(1))),
})).filter(chapter => chapter.heading);
if (chapters.length) {
  document.body.classList.add("reading-plan");
  const toolbar = document.createElement("nav");
  toolbar.className = "reading-toolbar";
  toolbar.setAttribute("aria-label", "本文の章移動");
  const label = document.createElement("label");
  label.textContent = "章へ移動";
  const select = document.createElement("select");
  for (const { link, heading } of chapters) select.add(new Option(link.textContent, heading.id));
  const field = document.createElement("span");
  field.className = "dads-select pp-select";
  const control = document.createElement("span");
  control.className = "dads-select__control";
  select.className = "dads-select__select";
  select.dataset.size = "sm";
  control.append(select);
  field.append(control);
  label.append(field);
  const contents = document.createElement("a");
  contents.href = "#章を選ぶ";
  contents.textContent = "章一覧";
  toolbar.append(label, contents);
  title.before(toolbar);

  function syncChapter() {
    let current = chapters[0];
    for (const chapter of chapters) {
      if (chapter.heading.getBoundingClientRect().top > toolbar.offsetHeight + 80) break;
      current = chapter;
    }
    select.value = current.heading.id;
    for (const { link } of chapters) {
      if (link === current.link) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
  }

  let frame;
  function scheduleSync() {
    if (frame !== undefined) return;
    frame = requestAnimationFrame(() => {
      frame = undefined;
      syncChapter();
    });
  }
  select.addEventListener("change", () => {
    const heading = document.getElementById(select.value);
    heading.tabIndex = -1;
    location.hash = heading.id;
    heading.focus({ preventScroll: true });
  });
  addEventListener("scroll", scheduleSync, { passive: true });
  addEventListener("resize", scheduleSync);
  addEventListener("hashchange", scheduleSync);
  syncChapter();
}
