/** @odoo-module **/

import { Component, onWillStart, onWillUnmount, useEffect, useRef, xml } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";

const GRID_COLOR = "rgba(148,163,184,0.18)";
const TICK_COLOR = "#64748b";

// options.plugins.vpkTarget = { value, axis: "x" | "y", label, color }
const targetLinePlugin = {
    id: "vpkTarget",
    afterDatasetsDraw(chart, _args, opts) {
        if (!opts || opts.value === undefined || opts.value === null) {
            return;
        }
        const axis = opts.axis || "y";
        const scale = chart.scales[axis];
        if (!scale) {
            return;
        }
        const pos = scale.getPixelForValue(opts.value);
        const { left, right, top, bottom } = chart.chartArea;
        const ctx = chart.ctx;
        ctx.save();
        ctx.strokeStyle = opts.color || "#f97316";
        ctx.lineWidth = 1.5;
        ctx.setLineDash([6, 4]);
        ctx.beginPath();
        if (axis === "x") {
            ctx.moveTo(pos, top);
            ctx.lineTo(pos, bottom);
        } else {
            ctx.moveTo(left, pos);
            ctx.lineTo(right, pos);
        }
        ctx.stroke();
        if (opts.label) {
            ctx.setLineDash([]);
            ctx.fillStyle = opts.color || "#f97316";
            ctx.font = `600 11px ${Chart.defaults.font.family}`;
            if (axis === "x") {
                ctx.textAlign = pos > right - 60 ? "right" : "left";
                ctx.fillText(opts.label, pos + (ctx.textAlign === "left" ? 4 : -4), top + 10);
            } else {
                ctx.textAlign = "right";
                ctx.fillText(opts.label, right, pos - 4);
            }
        }
        ctx.restore();
    },
};

export class BudgetMonitorChart extends Component {
    static template = xml`
        <div class="o_vpk_bmon_chart" t-att-style="'height:' + (props.height || 260) + 'px'">
            <canvas t-ref="canvas"/>
        </div>`;
    static props = {
        config: Object,
        height: { type: Number, optional: true },
    };

    setup() {
        this.canvasRef = useRef("canvas");
        this.chart = null;
        onWillStart(() => loadBundle("web.chartjs_lib"));
        useEffect(
            () => this.renderChart(),
            () => [JSON.stringify(this.props.config.data), JSON.stringify(this.props.config.options?.plugins?.vpkTarget || null), this.props.config.type]
        );
        onWillUnmount(() => {
            this.chart?.destroy();
            this.chart = null;
        });
    }

    styleScales(scales) {
        const styled = {};
        for (const [key, scale] of Object.entries(scales || {})) {
            styled[key] = {
                ...scale,
                border: { display: false, ...(scale.border || {}) },
                grid: { color: GRID_COLOR, drawTicks: false, ...(scale.grid || {}) },
                ticks: { color: TICK_COLOR, padding: 8, font: { size: 11 }, ...(scale.ticks || {}) },
            };
            if (scale.title) {
                styled[key].title = { color: TICK_COLOR, font: { size: 11, weight: "500" }, ...scale.title };
            }
        }
        return styled;
    }

    buildOptions(family) {
        const config = this.props.config;
        const options = config.options || {};
        const clickable = typeof options.onClick === "function";
        return {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 500, easing: "easeOutQuart" },
            ...options,
            ...(options.scales ? { scales: this.styleScales(options.scales) } : {}),
            elements: {
                bar: { borderRadius: 6, borderSkipped: false },
                point: { hoverBorderWidth: 3, hoverBorderColor: "#fff" },
                line: { borderWidth: 2.5 },
                ...(options.elements || {}),
            },
            onHover: (event, elements, chart) => {
                const canvas = chart.canvas;
                canvas.style.cursor = clickable && elements.length ? "pointer" : "default";
                options.onHover?.(event, elements, chart);
            },
            plugins: {
                ...(options.plugins || {}),
                legend: {
                    position: "bottom",
                    labels: {
                        font: { family, size: 12 },
                        color: "#475569",
                        usePointStyle: true,
                        pointStyle: "circle",
                        boxWidth: 8,
                        boxHeight: 8,
                        padding: 16,
                    },
                    ...(options.plugins?.legend || {}),
                },
                tooltip: {
                    backgroundColor: "rgba(15,23,42,0.92)",
                    titleColor: "#fff",
                    bodyColor: "#e2e8f0",
                    footerColor: "#94a3b8",
                    titleFont: { family, size: 13, weight: "600" },
                    bodyFont: { family, size: 12 },
                    footerFont: { family, size: 11, weight: "400" },
                    padding: 12,
                    cornerRadius: 10,
                    boxPadding: 6,
                    usePointStyle: true,
                    caretSize: 6,
                    ...(options.plugins?.tooltip || {}),
                },
            },
        };
    }

    renderChart() {
        const canvas = this.canvasRef.el;
        if (!canvas || typeof Chart === "undefined") {
            return;
        }
        const family = getComputedStyle(canvas).fontFamily || "sans-serif";
        Chart.defaults.font.family = family;
        const config = this.props.config;
        if (this.chart && this.chart.config.type === config.type) {
            this.chart.data = config.data;
            this.chart.options = this.buildOptions(family);
            this.chart.update();
            return;
        }
        this.chart?.destroy();
        this.chart = new Chart(canvas, {
            type: config.type,
            data: config.data,
            options: this.buildOptions(family),
            plugins: [targetLinePlugin],
        });
        document.fonts.ready.then(() => this.chart?.update("none"));
    }
}
