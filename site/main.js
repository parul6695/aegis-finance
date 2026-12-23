// Aegis landing page. It places the amber mark on the caught statement line. No analytics, no third-party scripts.

document.documentElement.classList.add("js");

// The mark sits exactly on the caught line, at any width.
function placeMark() {
  const sheet = document.querySelector(".sheet");
  const row = document.querySelector(".sheet tr.caught");
  const mark = document.querySelector(".mark");
  if (!sheet || !row || !mark) return;
  const s = sheet.getBoundingClientRect();
  const r = row.getBoundingClientRect();
  const pad = 4;
  const w = r.width + pad * 2, h = r.height + pad * 2;
  mark.style.top = `${r.top - s.top - pad}px`;
  mark.style.left = `${r.left - s.left - pad}px`;
  mark.style.width = `${w}px`;
  mark.style.height = `${h}px`;
  // Drawn at the row's real pixel size: a stretched viewBox would distort the dash length
  // and leave gaps in the outline.
  mark.setAttribute("viewBox", `0 0 ${w} ${h}`);
  const rect = mark.querySelector("rect");
  rect.setAttribute("x", 1.1); rect.setAttribute("y", 1.1);
  rect.setAttribute("width", w - 2.2); rect.setAttribute("height", h - 2.2);
  rect.setAttribute("rx", 7);
}
window.addEventListener("load", placeMark);
window.addEventListener("resize", placeMark);
document.fonts?.ready.then(placeMark);
