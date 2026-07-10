/**
 * dashboard.js — Worker Attendance System Frontend Logic
 * Handles: AJAX filter updates, chart refresh, live clock
 */

'use strict';

// ─── LIVE CLOCK ──────────────────────────────────────────────────────
function updateClock() {
  const el = document.getElementById('liveClock');
  if (!el) return;
  const now = new Date();
  el.textContent = now.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}
setInterval(updateClock, 1000);
updateClock();

// ─── AJAX FILTER REFRESH ─────────────────────────────────────────────
async function refreshDashboard(params) {
  try {
    const url = `/api/filter-attendance/?${new URLSearchParams(params)}`;
    const res = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
    const data = await res.json();
    if (data.success) {
      updateSummaryCards(data.summary);
    }
  } catch (e) {
    console.warn('Dashboard refresh failed:', e);
  }
}

function updateSummaryCards(summary) {
  const map = {
    'cardPresent':  summary.present_count,
    'cardAbsent':   summary.absent_count,
    'cardLate':     summary.late_count,
    'cardWorkers':  summary.total_workers,
    'cardAvgHrs':   summary.avg_working_hours,
    'cardRate':     summary.attendance_rate + '%',
  };
  for (const [id, val] of Object.entries(map)) {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  }
}

// ─── TABLE SEARCH ─────────────────────────────────────────────────────
function initTableSearch(inputId, tableId) {
  const input = document.getElementById(inputId);
  const table = document.getElementById(tableId);
  if (!input || !table) return;

  input.addEventListener('input', function() {
    const query = this.value.toLowerCase();
    const rows = table.querySelectorAll('tbody tr');
    rows.forEach(row => {
      row.style.display = row.textContent.toLowerCase().includes(query) ? '' : 'none';
    });
  });
}

// ─── SORT TABLE ───────────────────────────────────────────────────────
function initSortableTable(tableId) {
  const table = document.getElementById(tableId);
  if (!table) return;
  const headers = table.querySelectorAll('th');
  headers.forEach((th, idx) => {
    th.style.cursor = 'pointer';
    th.addEventListener('click', () => sortTable(table, idx));
  });
}

function sortTable(table, colIdx) {
  const tbody = table.querySelector('tbody');
  const rows = Array.from(tbody.querySelectorAll('tr'));
  const asc = table.dataset.sortDir !== 'asc';
  table.dataset.sortDir = asc ? 'asc' : 'desc';

  rows.sort((a, b) => {
    const aVal = a.cells[colIdx]?.textContent.trim() || '';
    const bVal = b.cells[colIdx]?.textContent.trim() || '';
    const aNum = parseFloat(aVal);
    const bNum = parseFloat(bVal);
    if (!isNaN(aNum) && !isNaN(bNum)) return asc ? aNum - bNum : bNum - aNum;
    return asc ? aVal.localeCompare(bVal) : bVal.localeCompare(aVal);
  });
  rows.forEach(row => tbody.appendChild(row));
}

// ─── CHART DEFAULTS ───────────────────────────────────────────────────
if (typeof Chart !== 'undefined') {
  Chart.defaults.color = '#94a3b8';
  Chart.defaults.font.family = 'DM Sans';
  Chart.defaults.borderColor = 'rgba(255,255,255,0.04)';
}

// ─── TOOLTIP DEFAULTS ─────────────────────────────────────────────────
const TOOLTIP_DEFAULTS = {
  backgroundColor: 'rgba(15,23,42,0.95)',
  titleColor: '#f1f5f9',
  bodyColor: '#94a3b8',
  borderColor: 'rgba(99,102,241,0.3)',
  borderWidth: 1,
  padding: 12,
  cornerRadius: 8,
};

// ─── INIT ON DOM READY ────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', function() {
  // Auto-submit selects in filter forms
  document.querySelectorAll('.filter-select').forEach(sel => {
    sel.addEventListener('change', function() {
      this.closest('form')?.submit();
    });
  });

  // Table search if present
  initTableSearch('tableSearch', 'mainTable');
  initSortableTable('mainTable');

  // Animate stat cards on load
  document.querySelectorAll('.stat-card').forEach((card, i) => {
    card.style.opacity = '0';
    card.style.transform = 'translateY(16px)';
    setTimeout(() => {
      card.style.transition = 'all 0.4s ease';
      card.style.opacity = '1';
      card.style.transform = 'translateY(0)';
    }, i * 60);
  });

  // Animate chart cards
  document.querySelectorAll('.chart-card').forEach((card, i) => {
    card.style.opacity = '0';
    setTimeout(() => {
      card.style.transition = 'opacity 0.5s ease';
      card.style.opacity = '1';
    }, 200 + i * 80);
  });

  console.log('WorkerAS Dashboard initialized ✓');
});
