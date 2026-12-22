
const selected = {};
const colorInput = document.querySelector("#color-input");
const sizeInput = document.querySelector("#size-input");
const submitBtn = document.querySelector("#submit-order");
const out = document.querySelector("#selection");

let available = {};
const availableBox = document.querySelector("[data-available]");
if (availableBox) {
    try {
        available = JSON.parse(availableBox.dataset.available);
    } catch (err) {
        available = {};
    }
}
const sizeChips = document.querySelectorAll('.chips[data-group="size"] .chip');

function update() {
    const ready = Boolean (selected.color && selected.size);
    if (colorInput) colorInput.value = selected.color || "";
    if (sizeInput) sizeInput.value = selected.size || "";
    if (submitBtn) submitBtn.disabled = !ready;
    if (out) {
        out.textContent = ready 
        ? `Selected: ${selected.color}, size ${selected.size}` 
        : "Please select a color and size.";
    }
}

function refreshSizes() {
    const wanted = (selected.color || "").toLowerCase();
    const key = Object.keys(available).find(c => c.toLowerCase() === wanted);
    const inStock = key ? available[key].map(String) : null;   // null = no color yet

    sizeChips.forEach(chip => {
        const unavailable = inStock !== null && !inStock.includes(chip.dataset.value);
        chip.disabled = unavailable;
        chip.classList.toggle("disabled", unavailable);
        if (unavailable && chip.classList.contains("active")) {
            chip.classList.remove("active");     
            delete selected.size;
        }
    });
}

document.querySelectorAll(".chips").forEach(group => {
    group.addEventListener("click", e => {
        const btn = e.target.closest(".chip");
        if (!btn) return;
        group.querySelectorAll(".chip").forEach(color => color.classList.remove("active"));
        btn.classList.add("active");
        selected[group.dataset.group] = btn.dataset.value;

        if (group.dataset.group === "color") {
            refreshSizes();
            if (window.showColorImage) showColorImage(selected.color);
        }
        update();
    });
});

refreshSizes();
update();

const gallery = document.querySelector("#gallery");
if (gallery) {
  const mainImg = gallery.querySelector("#main-img");
  const thumbs = [...gallery.querySelectorAll(".thumb")];

  function showImage(thumb) {
    mainImg.src = thumb.dataset.src;
    thumbs.forEach(t => t.classList.toggle("active", t === thumb));
  }
  thumbs.forEach(t => t.addEventListener("click", () => showImage(t)));

  window.showColorImage = function (color) {
    const key = (color || "").trim().toLowerCase();
    if (!key) return;
    const matches = thumbs.filter(t => t.dataset.color === key);
    thumbs.forEach(t => t.classList.toggle("match", matches.includes(t)));
    if (matches.length) showImage(matches[0]);
  };
}