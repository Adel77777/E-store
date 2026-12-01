
const selected = {};
const colorInput = document.querySelector("#color-input");
const sizeInput = document.querySelector("#size-input");
const submitBtn = document.querySelector("#submit-order");
const out = document.querySelector("#selection");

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

document.querySelectorAll(".chips").forEach(group => {
    group.addEventListener("click", e => {
        const btn = e.target.closest(".chip");
        if (!btn) return;
        group.querySelectorAll(".chip").forEach(color => color.classList.remove("active"));
        btn.classList.add("active");
        selected[group.dataset.group] = btn.dataset.value;

        update();
    });
});

update();