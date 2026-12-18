/**
 * Thanh tìm kiếm & lọc tái sử dụng (dùng chung cho Admin và Nhân viên)
 */
import { esc } from "../../utils/dom.js";

export function renderSearchBar({
  prefix = "search-bar",
  searchValue = "",
  placeholder = "Tìm kiếm...",
  selectPlaceholder = "Tất cả",
  selectValue = "",
  selectOptions = [],
  extraHtml = "",
  searchButtonText = "Tìm kiếm",
  resetButtonText = "Đặt lại",
} = {}) {
  const hasSelect = Array.isArray(selectOptions) && selectOptions.length > 0;

  return `
    <div class="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs flex flex-col sm:flex-row gap-3 items-stretch sm:items-center">
      <div class="relative flex-1">
        <input
          type="text"
          id="${esc(prefix)}-input"
          value="${esc(searchValue)}"
          placeholder="${esc(placeholder)}"
          class="w-full h-10 pl-3.5 pr-9 rounded-xl border border-slate-200 text-xs font-medium outline-hidden focus:border-[#DC2626]"
        />
      </div>

      ${
        hasSelect
          ? `
        <select
          id="${esc(prefix)}-select"
          class="h-10 px-3 rounded-xl border border-slate-200 bg-white text-xs font-semibold text-slate-700 outline-hidden focus:border-[#DC2626]"
        >
          <option value="">${esc(selectPlaceholder)}</option>
          ${selectOptions
            .map(
              (opt) =>
                `<option value="${esc(opt.value)}" ${String(selectValue) === String(opt.value) ? "selected" : ""}>${esc(opt.label)}</option>`,
            )
            .join("")}
        </select>
      `
          : ""
      }

      ${extraHtml}

      <button
        type="button"
        id="${esc(prefix)}-search-btn"
        class="h-10 px-4 rounded-xl bg-[#DC2626] hover:bg-[#B91C1C] text-white text-xs font-bold cursor-pointer whitespace-nowrap"
      >
        ${esc(searchButtonText)}
      </button>

      <button
        type="button"
        id="${esc(prefix)}-reset-btn"
        class="h-10 px-4 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-bold cursor-pointer whitespace-nowrap"
      >
        ${esc(resetButtonText)}
      </button>
    </div>
  `;
}

export function bindSearchBar({
  prefix = "search-bar",
  onSearch,
  onReset,
  onSelectChange,
} = {}) {
  const inputEl = document.getElementById(`${prefix}-input`);
  const selectEl = document.getElementById(`${prefix}-select`);
  const searchBtn = document.getElementById(`${prefix}-search-btn`);
  const resetBtn = document.getElementById(`${prefix}-reset-btn`);

  const triggerSearch = () => {
    onSearch?.({
      keyword: inputEl?.value?.trim() || "",
      selectValue: selectEl?.value ?? "",
    });
  };

  searchBtn?.addEventListener("click", triggerSearch);
  inputEl?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      triggerSearch();
    }
  });
  selectEl?.addEventListener("change", () => {
    if (onSelectChange) {
      onSelectChange(selectEl.value);
    } else {
      triggerSearch();
    }
  });
  resetBtn?.addEventListener("click", () => {
    if (inputEl) inputEl.value = "";
    if (selectEl) selectEl.value = "";
    onReset?.();
  });
}

export default { renderSearchBar, bindSearchBar };
