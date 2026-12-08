/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { BudgetMonitorChart } from "./budget_monitor_chart";

const DOC_TYPES = [
    { model: "purchase.request", label: "ใบขอซื้อ" },
    { model: "purchase.order", label: "PO" },
    { model: "purchase.contract", label: "สัญญา" },
    { model: "work.acceptance", label: "ตรวจรับ" },
    { model: "account.move", label: "เบิกจ่าย" },
];

const TONE_COLORS = { ok: "#10b981", warn: "#f59e0b", danger: "#ef4444", mute: "#94a3b8" };
const FUNNEL_COLORS = { requested: "#cbd5e1", engaged: "#6366f1", actual: "#f59e0b" };
const KIND_COLORS = ["#10b981", "#6366f1", "#f59e0b", "#ec4899", "#94a3b8"];

const PAL = {
    requested: "#cbd5e1",
    committed: "#6366f1",
    actual: "#f59e0b",
    remaining: "#e2e8f0",
    prior: "#94a3b8",
    plan: "#f97316",
};

function themePrimary() {
    const value = getComputedStyle(document.documentElement).getPropertyValue("--vpk-primary").trim();
    return /^#[0-9a-f]{6}$/i.test(value) ? value : "#0f766e";
}

function withAlpha(color, alpha) {
    if (/^#[0-9a-f]{6}$/i.test(color)) {
        const n = parseInt(color.slice(1), 16);
        return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${alpha})`;
    }
    return color;
}

function toM(amount) {
    return (amount || 0) / 1e6;
}

function fade(color, active) {
    return active ? color : withAlpha(color, 0.25);
}

function shortLabel(value) {
    const label = this.getLabelForValue(value);
    return label.length > 26 ? `${label.slice(0, 25)}…` : label;
}

export class VpkBudgetMonitorDashboard extends Component {
    static template = "vpk_budget.BudgetMonitorDashboard";
    static components = { BudgetMonitorChart };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.docTypes = DOC_TYPES;
        this.state = useState({
            ready: false,
            loading: false,
            tab: "overview",
            filters: {
                fiscal_year: false,
                budget_id: 0,
                quarter: 0,
                department_id: 0,
                section: "",
                fund_source_id: 0,
                stage: "",
                level: "unit",
            },
            data: null,
            sort: { key: "approved", desc: true },
            selectedDept: null,
            deptHistory: [],
            itemSearch: "",
            focus: null,
            expanded: {},
        });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.loading = true;
        const data = await this.orm.call("vpk.budget.monitor", "get_dashboard_data", [], {
            filters: { ...this.state.filters },
        });
        this.state.data = data;
        this.state.filters.fiscal_year = data.fiscal_year;
        this.state.filters.budget_id = data.budget_id;
        this.state.ready = true;
        this.state.loading = false;
        if (this.state.selectedDept) {
            const row = data.departments.rows.find((r) => r.id === this.state.selectedDept.id);
            this.state.selectedDept = row || null;
        }
    }

    setTab(tab) {
        this.state.tab = tab;
    }

    closeDept() {
        this.state.selectedDept = null;
    }

    // ------------------------------------------------------------------ filters
    async setFilter(name, value) {
        this.state.filters[name] = value;
        this.state.focus = null;
        if (name === "fiscal_year") {
            // Each year has its own budget books, so the book choice starts over.
            this.state.filters.budget_id = 0;
            this.state.selectedDept = null;
        }
        await this.load();
    }

    onSelect(name, ev, numeric = false) {
        const value = numeric ? Number(ev.target.value) || 0 : ev.target.value;
        return this.setFilter(name, value);
    }

    async resetFilters() {
        Object.assign(this.state.filters, {
            budget_id: 0,
            quarter: 0,
            department_id: 0,
            section: "",
            fund_source_id: 0,
            stage: "",
        });
        this.state.focus = null;
        await this.load();
    }

    toggleSection(key) {
        return this.setFilter("section", this.state.filters.section === key ? "" : key);
    }

    toggleFund(fund) {
        if (!fund.id) {
            return this.focusItems(`แหล่งเงิน: ${fund.name}`, (item) => !item.fund_id);
        }
        return this.setFilter("fund_source_id", this.state.filters.fund_source_id === fund.id ? 0 : fund.id);
    }

    // ------------------------------------------------------------------ focus (client-side drill)
    focusItems(label, predicate) {
        const keys = this.state.data.items.filter(predicate).map((item) => item.key);
        this.state.focus = { label, keys };
        this.state.itemSearch = "";
        this.state.tab = "items";
    }

    clearFocus() {
        this.state.focus = null;
    }

    focusMonth(index, section = "") {
        const month = this.state.data.month_labels[index];
        const label = section ? `เบิกจ่าย${this.sectionName(section)} เดือน ${month}` : `เบิกจ่ายเดือน ${month}`;
        return this.focusItems(label, (item) => item.monthly[index] > 0.005 && (!section || item.section === section));
    }

    focusDeptMonth(row, index) {
        const keys = new Set(row.item_keys);
        return this.focusItems(`${row.name} · เดือน ${this.state.data.month_labels[index]}`, (item) => keys.has(item.key) && item.monthly[index] > 0.005);
    }

    focusMatrix(row, section) {
        return this.focusItems(`${row.name} · ${this.sectionName(section)}`, (item) => item.department_id === row.id && item.section === section);
    }

    focusDecision(dec) {
        return this.focusItems(dec.label, (item) => item.decision === dec.key);
    }

    focusFunnel(step) {
        const predicates = {
            requested: (item) => item.requested > 0,
            approved: (item) => item.approved > 0,
            engaged: (item) => item.committed + item.actual > 0,
            actual: (item) => item.actual > 0,
        };
        return this.focusItems(step.label, predicates[step.key]);
    }

    focusAssetKind(row) {
        return this.focusItems(`ครุภัณฑ์: ${row.label}`, (item) => item.section === "asset" && (item.request_kind || "") === row.key);
    }

    sectionName(key) {
        return this.state.data.options.sections.find((s) => s.key === key)?.name || key;
    }

    sectionColor(key) {
        return this.state.data.types.rows.find((r) => r.key === key)?.color || "#94a3b8";
    }

    get hasActiveFilter() {
        const f = this.state.filters;
        return Boolean(f.budget_id || f.quarter || f.department_id || f.section || f.fund_source_id || f.stage);
    }

    toggleStage(stage) {
        return this.setFilter("stage", this.state.filters.stage === stage ? "" : stage);
    }

    indent(option) {
        return `${"\u00a0\u00a0\u00a0".repeat(option.depth || 0)}${option.depth ? "└ " : ""}${option.name}`;
    }

    // ------------------------------------------------------------------ format
    fmt(amount) {
        return new Intl.NumberFormat("th-TH", { maximumFractionDigits: 0 }).format(amount || 0);
    }

    fmtM(amount, digits = 2) {
        return new Intl.NumberFormat("th-TH", {
            minimumFractionDigits: digits,
            maximumFractionDigits: digits,
        }).format((amount || 0) / 1000000);
    }

    pct(value, digits = 1) {
        return `${(value || 0).toFixed(digits)}%`;
    }

    width(value, max) {
        const ratio = max ? (value || 0) / max : 0;
        return `width:${Math.max(0, Math.min(100, ratio * 100)).toFixed(2)}%`;
    }

    barPct(value) {
        return `width:${Math.max(0, Math.min(100, value || 0)).toFixed(2)}%`;
    }

    ratioBar(part, whole) {
        return this.barPct(whole ? ((part || 0) / whole) * 100 : 0);
    }

    markLeft(value) {
        return `left:${Math.max(0, Math.min(100, value || 0)).toFixed(2)}%`;
    }

    toneColor(tone) {
        return TONE_COLORS[tone] || TONE_COLORS.mute;
    }

    // ------------------------------------------------------------------ overview
    get kpi() {
        return this.state.data.kpi;
    }

    get funnelConfig() {
        const steps = this.state.data.funnel.steps;
        return {
            type: "bar",
            data: {
                labels: steps.map((s) => s.label),
                datasets: [
                    {
                        label: "ล้านบาท",
                        data: steps.map((s) => toM(s.amount)),
                        backgroundColor: steps.map((s) => FUNNEL_COLORS[s.key] || themePrimary()),
                        borderRadius: 6,
                        barPercentage: 0.8,
                        categoryPercentage: 0.9,
                    },
                ],
            },
            options: {
                indexAxis: "y",
                scales: {
                    x: { beginAtZero: true, title: { display: true, text: "ล้านบาท" } },
                    y: { grid: { display: false }, ticks: { callback: shortLabel } },
                },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.parsed.x.toFixed(2)} ลบ. · ${steps[ctx.dataIndex].pct_of_base.toFixed(0)}% ของยอดขอ`,
                            footer: () => "คลิกเพื่อดูรายการ",
                        },
                    },
                },
                onClick: (_ev, elements) => {
                    if (elements.length) {
                        this.focusFunnel(steps[elements[0].index]);
                    }
                },
            },
        };
    }

    get monthlyActual() {
        const totals = new Array(12).fill(0);
        for (const item of this.state.data.items) {
            item.monthly.forEach((amount, index) => (totals[index] += amount));
        }
        return totals;
    }

    get scurveConfig() {
        const s = this.state.data.scurve;
        const elapsed = this.state.data.months_elapsed;
        const monthly = this.monthlyActual;
        const primary = themePrimary();
        const datasets = [
            {
                label: "เบิกจ่ายจริงสะสม",
                data: s.actual.map((v) => (v === null ? null : toM(v))),
                borderColor: primary,
                backgroundColor: withAlpha(primary, 0.12),
                fill: true,
                tension: 0.3,
                spanGaps: false,
                pointRadius: 4,
                pointHoverRadius: 7,
                order: 1,
            },
            {
                label: "แผน / เป้าเบิกจ่ายสะสม",
                data: s.plan.map(toM),
                borderColor: PAL.plan,
                borderDash: [6, 4],
                tension: 0.2,
                pointRadius: 0,
                pointHoverRadius: 5,
                fill: false,
                order: 2,
            },
            {
                type: "bar",
                label: "เบิกจ่ายรายเดือน",
                data: monthly.map((v, i) => (i < elapsed ? toM(v) : null)),
                backgroundColor: withAlpha(PAL.committed, 0.3),
                hoverBackgroundColor: withAlpha(PAL.committed, 0.65),
                borderRadius: 4,
                order: 4,
            },
        ];
        if (s.prior && s.prior.length) {
            datasets.push({
                label: "ปีงบประมาณก่อน",
                data: s.prior.map(toM),
                borderColor: PAL.prior,
                tension: 0.3,
                pointRadius: 0,
                pointHoverRadius: 5,
                fill: false,
                order: 3,
            });
        }
        return {
            type: "line",
            data: { labels: [...s.labels], datasets },
            options: {
                interaction: { mode: "index", intersect: false },
                scales: {
                    y: { beginAtZero: true, title: { display: true, text: "ล้านบาท" } },
                    x: { grid: { display: false } },
                },
                plugins: {
                    tooltip: {
                        filter: (ctx) => ctx.parsed.y !== null,
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${ctx.parsed.y.toFixed(2)} ลบ.`,
                            footer: (items) => (items.length && items[0].dataIndex < elapsed ? "คลิกเพื่อดูรายการที่เบิกเดือนนี้" : ""),
                        },
                    },
                },
                onClick: (_ev, elements) => {
                    if (elements.length && elements[0].index < elapsed) {
                        this.focusMonth(elements[0].index);
                    }
                },
            },
        };
    }

    get fundConfig() {
        const funds = this.state.data.funds;
        const selected = this.state.filters.fund_source_id;
        return {
            type: "doughnut",
            data: {
                labels: funds.map((f) => f.name),
                datasets: [
                    {
                        data: funds.map((f) => toM(f.approved || f.requested)),
                        backgroundColor: funds.map((f) => fade(f.color, !selected || f.id === selected)),
                        hoverOffset: 12,
                        offset: funds.map((f) => (selected && f.id === selected ? 10 : 0)),
                        borderWidth: 2,
                        borderColor: "#fff",
                    },
                ],
            },
            options: {
                cutout: "62%",
                layout: { padding: 8 },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.label}: ${ctx.parsed.toFixed(2)} ลบ. (${funds[ctx.dataIndex].share_pct.toFixed(0)}%)`,
                            footer: () => (selected ? "คลิกอีกครั้งเพื่อยกเลิกตัวกรอง" : "คลิกเพื่อกรองทั้ง dashboard"),
                        },
                    },
                },
                onClick: (_ev, elements) => {
                    if (elements.length) {
                        this.toggleFund(funds[elements[0].index]);
                    }
                },
            },
        };
    }

    get exceptionCount() {
        return this.state.data.exceptions.reduce((sum, g) => sum + g.entries.length, 0);
    }

    visibleEntries(group) {
        return this.state.expanded[group.key] ? group.entries : group.entries.slice(0, 5);
    }

    toggleExpanded(key) {
        this.state.expanded[key] = !this.state.expanded[key];
    }

    openException(entry) {
        if (entry.item_key) {
            const item = this.itemByKey(entry.item_key);
            if (item) {
                return this.openRequest(item);
            }
        }
        if (entry.res_model) {
            return this.openRecord(entry.res_model, entry.res_id);
        }
        if (entry.department_id !== undefined) {
            this.state.tab = "departments";
            const row = this.state.data.departments.rows.find((r) => r.id === entry.department_id);
            if (row) {
                return this.selectDept(row);
            }
        }
    }

    // ------------------------------------------------------------------ departments
    get sortedDepartments() {
        const { key, desc } = this.state.sort;
        const rows = [...this.state.data.departments.rows];
        rows.sort((a, b) => {
            const av = a[key];
            const bv = b[key];
            if (typeof av === "string") {
                return desc ? bv.localeCompare(av, "th") : av.localeCompare(bv, "th");
            }
            return desc ? bv - av : av - bv;
        });
        return rows;
    }

    sortBy(key) {
        if (this.state.sort.key === key) {
            this.state.sort.desc = !this.state.sort.desc;
        } else {
            this.state.sort.key = key;
            this.state.sort.desc = key !== "name";
        }
    }

    sortIcon(key) {
        if (this.state.sort.key !== key) {
            return "";
        }
        return this.state.sort.desc ? " ▾" : " ▴";
    }

    get deptBars() {
        return [...this.state.data.departments.rows]
            .filter((r) => r.approved > 0)
            .sort((a, b) => b.actual_pct - a.actual_pct);
    }

    isSelectedDept(row) {
        return Boolean(this.state.selectedDept && this.state.selectedDept.id === row.id);
    }

    get deptRateHeight() {
        return Math.max(180, this.deptBars.length * 24 + 60);
    }

    get deptRateConfig() {
        const rows = this.deptBars;
        const target = this.state.data.departments.target_pct;
        const anySelected = Boolean(this.state.selectedDept);
        return {
            type: "bar",
            data: {
                labels: rows.map((r) => r.name),
                datasets: [
                    {
                        label: "% เบิกจ่าย",
                        data: rows.map((r) => r.actual_pct),
                        backgroundColor: rows.map((r) => fade(this.toneColor(r.tone), !anySelected || this.isSelectedDept(r))),
                        borderRadius: 4,
                        barThickness: 14,
                    },
                ],
            },
            options: {
                indexAxis: "y",
                scales: {
                    x: { beginAtZero: true, suggestedMax: Math.max(100, target), ticks: { callback: (v) => `${v}%` } },
                    y: { grid: { display: false }, ticks: { autoSkip: false, callback: shortLabel } },
                },
                plugins: {
                    legend: { display: false },
                    vpkTarget: { value: target, axis: "x", label: `เป้า ${target.toFixed(0)}%` },
                    tooltip: {
                        callbacks: {
                            title: (items) => rows[items[0].dataIndex].name,
                            label: (ctx) => {
                                const r = rows[ctx.dataIndex];
                                return [
                                    `เบิกจ่าย ${r.actual_pct.toFixed(1)}% (เป้า ${target.toFixed(0)}%)`,
                                    `อนุมัติ ${this.fmtM(r.approved)} ลบ. · เบิก ${this.fmtM(r.actual)} ลบ.`,
                                ];
                            },
                            footer: () => "คลิกเพื่อดูรายละเอียดหน่วยงาน",
                        },
                    },
                },
                onClick: (_ev, elements) => {
                    if (elements.length) {
                        this.selectDept(rows[elements[0].index]);
                    }
                },
            },
        };
    }

    get deptStackRows() {
        return [...this.state.data.departments.rows]
            .filter((r) => r.approved > 0)
            .sort((a, b) => b.approved - a.approved)
            .slice(0, 15);
    }

    get deptStackHeight() {
        return Math.max(200, this.deptStackRows.length * 28 + 70);
    }

    get deptStackConfig() {
        const rows = this.deptStackRows;
        const anySelected = Boolean(this.state.selectedDept);
        const alpha = (color) => rows.map((r) => fade(color, !anySelected || this.isSelectedDept(r)));
        return {
            type: "bar",
            data: {
                labels: rows.map((r) => r.name),
                datasets: [
                    { label: "เบิกจ่าย", data: rows.map((r) => toM(r.actual)), backgroundColor: alpha(PAL.actual), borderRadius: 3 },
                    { label: "ผูกพัน", data: rows.map((r) => toM(r.committed)), backgroundColor: alpha(PAL.committed), borderRadius: 3 },
                    {
                        label: "คงเหลือ",
                        data: rows.map((r) => toM(Math.max(r.approved - r.committed - r.actual, 0))),
                        backgroundColor: alpha(PAL.remaining),
                        borderRadius: 3,
                    },
                ],
            },
            options: {
                indexAxis: "y",
                interaction: { mode: "index", intersect: false, axis: "y" },
                scales: {
                    x: { stacked: true, beginAtZero: true, title: { display: true, text: "ล้านบาท" } },
                    y: { stacked: true, grid: { display: false }, ticks: { autoSkip: false, callback: shortLabel } },
                },
                plugins: {
                    tooltip: {
                        callbacks: {
                            title: (items) => rows[items[0].dataIndex].name,
                            label: (ctx) => `${ctx.dataset.label}: ${ctx.parsed.x.toFixed(2)} ลบ.`,
                            footer: (items) => `อนุมัติรวม ${this.fmtM(rows[items[0].dataIndex].approved)} ลบ. · คลิกเพื่อดูรายละเอียด`,
                        },
                    },
                },
                onClick: (_ev, elements) => {
                    if (elements.length) {
                        this.selectDept(rows[elements[0].index]);
                    }
                },
            },
        };
    }

    heatStyle(value, index) {
        const d = this.state.data.departments;
        if (index >= d.months_elapsed) {
            return "background:#f1f5f9;color:#cbd5e1";
        }
        if (!value) {
            return "background:#f8fafc;color:#94a3b8";
        }
        const ratio = Math.min(1, value / (d.heat_max || 1));
        const alpha = (0.1 + ratio * 0.85).toFixed(2);
        return `background:${withAlpha(themePrimary(), alpha)};color:${ratio > 0.5 ? "#fff" : "#0f172a"}`;
    }

    get scatterConfig() {
        const rows = this.state.data.departments.rows.filter((r) => r.approved > 0);
        const target = this.state.data.departments.target_pct;
        const maxX = Math.max(...rows.map((r) => r.approved / 1e6), 1);
        return {
            type: "scatter",
            data: {
                datasets: [
                    {
                        label: "หน่วยงาน",
                        data: rows.map((r) => ({ x: r.approved / 1e6, y: r.actual_pct, name: r.name, id: r.id })),
                        backgroundColor: rows.map((r) => this.toneColor(r.tone)),
                        borderColor: rows.map((r) => (this.isSelectedDept(r) ? "#0f172a" : "#fff")),
                        borderWidth: rows.map((r) => (this.isSelectedDept(r) ? 3 : 1)),
                        pointRadius: 7,
                        pointHoverRadius: 9,
                    },
                    {
                        type: "line",
                        label: `เป้า ${target.toFixed(0)}%`,
                        data: [
                            { x: 0, y: target },
                            { x: maxX * 1.05, y: target },
                        ],
                        borderColor: PAL.plan,
                        borderDash: [6, 4],
                        pointRadius: 0,
                    },
                ],
            },
            options: {
                scales: {
                    x: { beginAtZero: true, title: { display: true, text: "วงเงินอนุมัติ (ล้านบาท)" } },
                    y: { beginAtZero: true, suggestedMax: 100, title: { display: true, text: "% เบิกจ่าย" } },
                },
                plugins: {
                    tooltip: {
                        callbacks: {
                            label: (ctx) =>
                                ctx.raw.name
                                    ? `${ctx.raw.name}: ${ctx.raw.x.toFixed(2)} ลบ. · เบิก ${ctx.raw.y.toFixed(1)}%`
                                    : ctx.dataset.label,
                        },
                    },
                },
                onClick: (_ev, elements) => {
                    const el = elements.find((e) => e.datasetIndex === 0);
                    if (el) {
                        const point = rows[el.index];
                        this.selectDept(point);
                    }
                },
            },
        };
    }

    async selectDept(row) {
        if (this.state.selectedDept && this.state.selectedDept.id === row.id) {
            this.state.selectedDept = null;
            return;
        }
        this.state.selectedDept = row;
        this.state.deptHistory = [];
        if (row.id) {
            this.state.deptHistory = await this.orm.call(
                "vpk.budget.monitor",
                "get_department_history",
                [row.id],
                { filters: { ...this.state.filters } }
            );
        }
    }

    get selectedDeptItems() {
        const keys = new Set(this.state.selectedDept?.item_keys || []);
        return this.state.data.items.filter((item) => keys.has(item.key));
    }

    get historyConfig() {
        const rows = this.state.deptHistory;
        return {
            type: "bar",
            data: {
                labels: rows.map((r) => r.year),
                datasets: [
                    { label: "ขอตั้ง", data: rows.map((r) => r.requested / 1e6), backgroundColor: PAL.requested, borderRadius: 4 },
                    { label: "อนุมัติ", data: rows.map((r) => r.approved / 1e6), backgroundColor: themePrimary(), borderRadius: 4 },
                    { label: "ใช้จริง", data: rows.map((r) => r.actual / 1e6), backgroundColor: PAL.actual, borderRadius: 4 },
                ],
            },
            options: {
                scales: {
                    y: { beginAtZero: true, title: { display: true, text: "ล้านบาท" } },
                    x: { grid: { display: false } },
                },
            },
        };
    }

    get historyHasData() {
        return this.state.deptHistory.some((r) => r.requested || r.approved || r.actual);
    }

    // ------------------------------------------------------------------ types
    get typeConfig() {
        const rows = this.state.data.types.rows;
        const selected = this.state.filters.section;
        const colors = (color) => rows.map((r) => fade(color, !selected || r.key === selected));
        return {
            type: "bar",
            data: {
                labels: rows.map((r) => r.name),
                datasets: [
                    { label: "ขอตั้ง", data: rows.map((r) => toM(r.requested)), backgroundColor: colors(PAL.requested), borderRadius: 4 },
                    { label: "อนุมัติ", data: rows.map((r) => toM(r.approved)), backgroundColor: colors(themePrimary()), borderRadius: 4 },
                    { label: "ผูกพัน", data: rows.map((r) => toM(r.committed)), backgroundColor: colors(PAL.committed), borderRadius: 4 },
                    { label: "เบิกจ่าย", data: rows.map((r) => toM(r.actual)), backgroundColor: colors(PAL.actual), borderRadius: 4 },
                ],
            },
            options: {
                interaction: { mode: "index", intersect: false },
                scales: {
                    y: { beginAtZero: true, title: { display: true, text: "ล้านบาท" } },
                    x: { grid: { display: false } },
                },
                plugins: {
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${ctx.parsed.y.toFixed(2)} ลบ.`,
                            footer: (items) =>
                                rows[items[0].dataIndex].key === selected ? "คลิกอีกครั้งเพื่อยกเลิกตัวกรอง" : "คลิกเพื่อกรองทั้ง dashboard",
                        },
                    },
                },
                onClick: (_ev, elements) => {
                    if (elements.length) {
                        this.toggleSection(rows[elements[0].index].key);
                    }
                },
            },
        };
    }

    get matrixChartRows() {
        return this.state.data.types.matrix.rows.filter((r) => r.total > 0).slice(0, 15);
    }

    get matrixChartConfig() {
        const rows = this.matrixChartRows;
        const sections = this.state.data.options.sections;
        return {
            type: "bar",
            data: {
                labels: rows.map((r) => r.name),
                datasets: sections.map((sec, index) => ({
                    label: sec.name,
                    data: rows.map((r) => toM(r.cells[index])),
                    backgroundColor: this.sectionColor(sec.key),
                    borderRadius: 3,
                })),
            },
            options: {
                indexAxis: "y",
                scales: {
                    x: { stacked: true, beginAtZero: true, title: { display: true, text: "ล้านบาท" } },
                    y: { stacked: true, grid: { display: false }, ticks: { autoSkip: false, callback: shortLabel } },
                },
                plugins: {
                    tooltip: {
                        callbacks: {
                            title: (items) => rows[items[0].dataIndex].name,
                            label: (ctx) => `${ctx.dataset.label}: ${ctx.parsed.x.toFixed(2)} ลบ.`,
                            footer: () => "คลิกเพื่อดูรายการ",
                        },
                    },
                },
                onClick: (_ev, elements) => {
                    if (elements.length) {
                        const el = elements[0];
                        this.focusMatrix(rows[el.index], sections[el.datasetIndex].key);
                    }
                },
            },
        };
    }

    get matrixChartHeight() {
        return Math.max(200, this.matrixChartRows.length * 26 + 70);
    }

    get assetKindConfig() {
        const split = this.state.data.types.asset.split;
        return {
            type: "doughnut",
            data: {
                labels: split.map((r) => r.label),
                datasets: [
                    {
                        data: split.map((r) => r.count),
                        backgroundColor: split.map((_r, i) => KIND_COLORS[i % KIND_COLORS.length]),
                        hoverOffset: 10,
                        borderWidth: 2,
                        borderColor: "#fff",
                    },
                ],
            },
            options: {
                cutout: "58%",
                layout: { padding: 6 },
                plugins: {
                    legend: { position: "right" },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.label}: ${ctx.parsed} รายการ · อนุมัติ ${this.fmtM(split[ctx.dataIndex].approved)} ลบ.`,
                            footer: () => "คลิกเพื่อดูรายการ",
                        },
                    },
                },
                onClick: (_ev, elements) => {
                    if (elements.length) {
                        this.focusAssetKind(split[elements[0].index]);
                    }
                },
            },
        };
    }

    kindColor(index) {
        return KIND_COLORS[index % KIND_COLORS.length];
    }

    get materialConfig() {
        const m = this.state.data.types.material;
        const labels = this.state.data.month_labels;
        const elapsed = this.state.data.months_elapsed;
        return {
            type: "bar",
            data: {
                labels: [...labels],
                datasets: [
                    {
                        label: "ใช้จริงรายเดือน",
                        data: m.monthly.map((v, i) => (i < elapsed ? v / 1e6 : null)),
                        backgroundColor: themePrimary(),
                        borderRadius: 4,
                    },
                    {
                        type: "line",
                        label: "แผนเฉลี่ยต่อเดือน",
                        data: labels.map(() => m.plan_monthly / 1e6),
                        borderColor: PAL.plan,
                        borderDash: [6, 4],
                        pointRadius: 0,
                    },
                ],
            },
            options: {
                interaction: { mode: "index", intersect: false },
                scales: {
                    y: { beginAtZero: true, title: { display: true, text: "ล้านบาท" } },
                    x: { grid: { display: false } },
                },
                plugins: {
                    tooltip: {
                        filter: (ctx) => ctx.parsed.y !== null,
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${ctx.parsed.y.toFixed(2)} ลบ.`,
                            footer: (items) => (items.length && items[0].dataIndex < elapsed ? "คลิกเพื่อดูรายการวัสดุที่เบิกเดือนนี้" : ""),
                        },
                    },
                },
                onClick: (_ev, elements) => {
                    if (elements.length && elements[0].index < elapsed) {
                        this.focusMonth(elements[0].index, "material");
                    }
                },
            },
        };
    }

    treemapStyle(node, total, color) {
        const grow = total ? node.value / total : 1;
        const base = `flex:${Math.max(grow, 0.0001)} 1 0;`;
        return color ? `${base}--tm-color:${color};` : base;
    }

    get treemapTotal() {
        return this.state.data.types.treemap.reduce((sum, s) => sum + s.value, 0);
    }

    matrixStyle(value) {
        const max = this.state.data.types.matrix.max || 1;
        if (!value) {
            return "color:#cbd5e1";
        }
        const ratio = Math.min(1, value / max);
        return `background:${withAlpha(PAL.committed, (0.08 + ratio * 0.7).toFixed(2))};color:${ratio > 0.55 ? "#fff" : "#312e81"}`;
    }

    filterByCategory(name) {
        return this.focusItems(`หมวด: ${name}`, (item) => item.category === name);
    }

    // ------------------------------------------------------------------ items
    itemByKey(key) {
        return this.state.data.items.find((item) => item.key === key);
    }

    itemsByKeys(keys) {
        const set = new Set(keys || []);
        return this.state.data.items.filter((item) => set.has(item.key));
    }

    get filteredItems() {
        const term = (this.state.itemSearch || "").trim().toLowerCase();
        let items = this.state.data.items;
        if (this.state.focus) {
            const keys = new Set(this.state.focus.keys);
            items = items.filter((item) => keys.has(item.key));
        }
        if (!term) {
            return items;
        }
        return items.filter((item) =>
            [item.name, item.department, item.request_name, item.category, item.fund, item.stage_label]
                .join(" ")
                .toLowerCase()
                .includes(term)
        );
    }

    get filteredTotals() {
        return this.filteredItems.reduce(
            (sum, item) => {
                sum.requested += item.requested;
                sum.approved += item.approved;
                sum.actual += item.actual;
                return sum;
            },
            { requested: 0, approved: 0, actual: 0 }
        );
    }

    onItemSearch(ev) {
        this.state.itemSearch = ev.target.value;
    }

    stageTone(stage) {
        if (stage === "rejected") {
            return "danger";
        }
        if (stage === "disbursed") {
            return "ok";
        }
        if (["draft", "plan_review", "committee"].includes(stage)) {
            return "mute";
        }
        return "info";
    }

    docCount(item, model) {
        return (item.docs[model] || []).length;
    }

    // ------------------------------------------------------------------ navigation
    openRecord(model, id) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openRequest(item) {
        if (item.request_id) {
            return this.openRecord("departmental.budget.request", item.request_id);
        }
        if (item.budget_line_ids.length) {
            return this.openRecord("budget.lines", item.budget_line_ids[0]);
        }
    }

    openDocs(item, docType) {
        const ids = item.docs[docType.model] || [];
        if (!ids.length) {
            return;
        }
        if (ids.length === 1) {
            return this.openRecord(docType.model, ids[0]);
        }
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: `${docType.label} · ${item.name}`,
            res_model: docType.model,
            domain: [["id", "in", ids]],
            views: [
                [false, "list"],
                [false, "form"],
            ],
            target: "current",
        });
    }

    async exportExcel() {
        const result = await this.orm.call("vpk.budget.monitor", "export_xlsx", [], {
            filters: { ...this.state.filters },
        });
        const link = document.createElement("a");
        link.href = result.url;
        link.download = result.name;
        document.body.appendChild(link);
        link.click();
        link.remove();
    }

    printReport() {
        window.print();
    }
}

registry.category("actions").add("vpk_budget_monitor_dashboard", VpkBudgetMonitorDashboard);
