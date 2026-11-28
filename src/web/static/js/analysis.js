/* 数据分析页：Chart.js 九图、滚动入场、悬停提示与地区切换 */
(function () {
    "use strict";

    const DATA = window.ANALYSIS_DATA || {};
    if (!window.Chart || !DATA.summary) return;

    Chart.defaults.font.family = '"Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif';
    Chart.defaults.color = "#5d7082";
    Chart.defaults.borderColor = "rgba(225, 232, 239, 0.85)";
    Chart.defaults.plugins.tooltip.backgroundColor = "rgba(7, 26, 44, 0.94)";
    Chart.defaults.plugins.tooltip.padding = 11;
    Chart.defaults.plugins.tooltip.cornerRadius = 9;
    Chart.defaults.plugins.tooltip.titleFont = { size: 11, weight: "700" };
    Chart.defaults.plugins.tooltip.bodyFont = { size: 10 };
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 8;

    let motionOK = document.visibilityState === "visible" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches && new URLSearchParams(location.search).get("static") !== "1";
    const duration = (value) => motionOK ? value : 0;

    const palette = ["#0f9b8e", "#2bb3c0", "#77c8bf", "#f2a33c", "#ef6f5c", "#8fbf5f", "#5c8fa8"];
    const charts = {};
    const money = (value, symbol) => {
        const amount = Number(value || 0);
        return amount <= 0 ? "免费" : symbol + amount.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    };
    const baseBar = (horizontal) => ({
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: duration(950), easing: "easeOutQuart" },
        interaction: { mode: "nearest", intersect: false },
        plugins: { legend: { display: false } },
        scales: horizontal
            ? {
                x: { beginAtZero: true, grid: { color: "rgba(225,232,239,0.7)" }, ticks: { font: { size: 9 }, maxTicksLimit: 6 } },
                y: { grid: { display: false }, ticks: { font: { size: 10 }, autoSkip: false } },
            }
            : {
                x: { grid: { display: false }, ticks: { font: { size: 9 }, maxRotation: 28 } },
                y: { beginAtZero: true, grid: { color: "rgba(225,232,239,0.7)" }, ticks: { font: { size: 9 }, maxTicksLimit: 6 } },
            },
    });

    function mount(id, canvas, config, card) {
        if (!canvas || !canvas.parentElement) return;
        charts[id] = new Chart(canvas, config);
        card?.classList.add("loaded");
    }

    function buildGenre(card) {
        const rows = DATA.genres || [];
        const canvas = document.getElementById("genreChart");
        mount("genre", canvas, {
            type: "bar",
            data: {
                labels: rows.map((row) => row.name),
                datasets: [{
                    data: rows.map((row) => row.value),
                    backgroundColor: rows.map((_, index) => palette[index % palette.length]),
                    borderRadius: 6,
                    barThickness: 14,
                }],
            },
            options: {
                ...baseBar(true),
                indexAxis: "y",
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const row = rows[ctx.dataIndex];
                                return `${row.value} 款 · 覆盖 ${(row.share * 100).toFixed(1)}%`;
                            },
                        },
                    },
                },
            },
        }, card);
    }

    function buildPrice(card) {
        const rows = DATA.price_bands || [];
        const canvas = document.getElementById("priceChart");
        mount("price", canvas, {
            data: {
                labels: rows.map((row) => row.band),
                datasets: [
                    {
                        type: "bar",
                        label: "游戏数",
                        data: rows.map((row) => row.value),
                        backgroundColor: ["#0f9b8e", "#2bb3c0", "#77c8bf", "#f2a33c", "#ef6f5c"],
                        borderRadius: 7,
                        barThickness: 34,
                        yAxisID: "y",
                    },
                    {
                        type: "line",
                        label: "占比",
                        data: rows.map((row) => +(row.share * 100).toFixed(1)),
                        borderColor: "#f2a33c",
                        backgroundColor: "rgba(242,163,60,0.12)",
                        pointBackgroundColor: "#f2a33c",
                        pointRadius: 4,
                        tension: 0.28,
                        yAxisID: "y1",
                    },
                ],
            },
            options: {
                ...baseBar(false),
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { display: true, position: "bottom", labels: { font: { size: 9 } } },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const row = rows[ctx.dataIndex];
                                return ctx.datasetIndex === 0
                                    ? `${row.value} 款游戏`
                                    : `占比 ${(row.share * 100).toFixed(1)}%`;
                            },
                        },
                    },
                },
                scales: {
                    x: { grid: { display: false }, ticks: { font: { size: 9 } } },
                    y: { beginAtZero: true, grid: { color: "rgba(225,232,239,0.7)" }, ticks: { font: { size: 9 }, precision: 0 } },
                    y1: { beginAtZero: true, position: "right", grid: { display: false }, ticks: { font: { size: 9 }, callback: (value) => value + "%" } },
                },
            },
        }, card);
    }

    function buildTag(card) {
        const rows = DATA.tags || [];
        const canvas = document.getElementById("tagChart");
        mount("tag", canvas, {
            type: "bar",
            data: {
                labels: rows.map((row) => row.name),
                datasets: [{
                    data: rows.map((row) => row.value),
                    backgroundColor: rows.map((_, index) => index < 3 ? "#0f9b8e" : index < 8 ? "#2bb3c0" : "#a8d8d2"),
                    borderRadius: 5,
                    barThickness: 10,
                }],
            },
            options: {
                ...baseBar(true),
                indexAxis: "y",
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const row = rows[ctx.dataIndex];
                                return `${row.value} 款 · 覆盖 ${(row.share * 100).toFixed(1)}%`;
                            },
                        },
                    },
                },
            },
        }, card);
    }

    function buildDiscount(card) {
        const rows = DATA.discount_bands || [];
        const canvas = document.getElementById("discountChart");
        mount("discount", canvas, {
            type: "bar",
            data: {
                labels: rows.map((row) => row.band),
                datasets: [{
                    data: rows.map((row) => row.value),
                    backgroundColor: rows.map((_, index) => index === 0 ? "#a8b6c3" : palette[index % palette.length]),
                    borderRadius: 7,
                    barThickness: 30,
                }],
            },
            options: {
                ...baseBar(false),
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const row = rows[ctx.dataIndex];
                                return `${row.value} 款 · 平均折扣 ${row.avg_discount}%`;
                            },
                        },
                    },
                },
            },
        }, card);
    }

    function buildRegion(card) {
        const select = document.getElementById("regionSelect");
        const canvas = document.getElementById("regionChart");
        const regions = DATA.regions || [];
        const first = regions.find((region) => region.code === (select?.value || "CN")) || regions[0];
        if (!first || !canvas) return;
        const rows = first.rows.slice(0, 10);
        const labels = rows.map((row) => `#${row.rank} ${row.title}`);
        const values = rows.map((row) => Math.max(1, 11 - row.rank));
        const symbols = rows.map(() => first.symbol);

        const config = {
            type: "bar",
            data: {
                labels,
                datasets: [{
                    data: values,
                    backgroundColor: rows.map((_, index) => index < 3 ? "#f2a33c" : palette[index % palette.length]),
                    borderRadius: 6,
                    barThickness: 14,
                }],
            },
            options: {
                ...baseBar(true),
                indexAxis: "y",
                scales: {
                    x: { beginAtZero: true, max: 11, grid: { color: "rgba(225,232,239,0.7)" }, ticks: { display: false } },
                    y: { grid: { display: false }, ticks: { font: { size: 9 }, autoSkip: false } },
                },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const row = rows[ctx.dataIndex];
                                return `#${row.rank} · ${money(row.price, symbols[ctx.dataIndex])}${row.discount ? " · -" + row.discount + "%" : ""}`;
                            },
                             title: (items) => rows[items[0].dataIndex].title,
                        },
                    },
                },
            },
        };
        mount("region", canvas, config, card);

        select?.addEventListener("change", () => {
            const region = regions.find((item) => item.code === select.value);
            if (!region) return;
            const nextRows = region.rows.slice(0, 10);
            const chart = charts.region;
            chart.data.labels = nextRows.map((row) => `#${row.rank} ${row.title}`);
            chart.data.datasets[0].data = nextRows.map((row) => Math.max(1, 11 - row.rank));
            chart.data.datasets[0].backgroundColor = nextRows.map((_, index) => index < 3 ? "#f2a33c" : palette[index % palette.length]);
            chart.options.plugins.tooltip.callbacks.label = (ctx) => {
                const row = nextRows[ctx.dataIndex];
                return `#${row.rank} · ${money(row.price, region.symbol)}${row.discount ? " · -" + row.discount + "%" : ""}`;
            };
            chart.options.plugins.tooltip.callbacks.title = (items) => nextRows[items[0].dataIndex].title;
            chart.update();
            card?.classList.add("loaded");
        });
    }

    function buildSentiment(card) {
        const canvas = document.getElementById("sentimentChart");
        const data = DATA.sentiment || { positive: 0, negative: 0, total: 0 };
        const centerText = {
            id: "centerText",
            afterDraw(chart) {
                const { ctx, chartArea } = chart;
                if (!chartArea) return;
                const rate = data.total ? (data.positive / data.total * 100).toFixed(1) : "0.0";
                ctx.save();
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
                ctx.fillStyle = "#0b1f33";
                ctx.font = '700 20px "Segoe UI", "Microsoft YaHei", sans-serif';
                ctx.fillText(rate + "%", (chartArea.left + chartArea.right) / 2, (chartArea.top + chartArea.bottom) / 2 - 4);
                ctx.fillStyle = "#67788a";
                ctx.font = '10px "Segoe UI", "Microsoft YaHei", sans-serif';
                ctx.fillText("好评率", (chartArea.left + chartArea.right) / 2, (chartArea.top + chartArea.bottom) / 2 + 16);
                ctx.restore();
            },
        };
        mount("sentiment", canvas, {
            type: "doughnut",
            data: {
                labels: ["好评", "差评"],
                datasets: [{
                    data: [data.positive, data.negative],
                    backgroundColor: ["#0f9b8e", "#ef6f5c"],
                    borderColor: "#ffffff",
                    borderWidth: 4,
                    hoverOffset: 9,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "62%",
                animation: { animateRotate: motionOK, duration: duration(1100), easing: "easeOutQuart" },
                plugins: {
                    legend: { position: "bottom", labels: { font: { size: 9 }, padding: 12 } },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.label} ${ctx.raw} 条 · ${(ctx.raw / (data.total || 1) * 100).toFixed(1)}%`,
                        },
                    },
                },
            },
            plugins: [centerText],
        }, card);
    }

    function buildTimeline(card) {
        const rows = DATA.timeline || [];
        const canvas = document.getElementById("timelineChart");
        mount("timeline", canvas, {
            type: "line",
            data: {
                labels: rows.map((row) => row.date.slice(5)),
                datasets: [
                    {
                        label: "好评",
                        data: rows.map((row) => row.positive),
                        borderColor: "#0f9b8e",
                        backgroundColor: "rgba(15,155,142,0.12)",
                        fill: true,
                        tension: 0.28,
                        pointRadius: 2,
                        pointHoverRadius: 5,
                    },
                    {
                        label: "差评",
                        data: rows.map((row) => row.negative),
                        borderColor: "#ef6f5c",
                        backgroundColor: "rgba(239,111,92,0.10)",
                        fill: true,
                        tension: 0.28,
                        pointRadius: 2,
                        pointHoverRadius: 5,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: { duration: duration(1000), easing: "easeOutQuart" },
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { position: "bottom", labels: { font: { size: 9 }, padding: 12 } },
                    tooltip: {
                        callbacks: {
                            title: (items) => "2026-" + items[0].label,
                            label: (ctx) => `${ctx.dataset.label} ${ctx.raw} 条`,
                        },
                    },
                },
                scales: {
                    x: { grid: { display: false }, ticks: { font: { size: 9 }, maxTicksLimit: 10 } },
                    y: { beginAtZero: true, grid: { color: "rgba(225,232,239,0.7)" }, ticks: { font: { size: 9 }, precision: 0 } },
                },
            },
        }, card);
    }

    function buildDeveloper(card) {
        const rows = DATA.developers || [];
        const canvas = document.getElementById("developerChart");
        mount("developer", canvas, {
            type: "bar",
            data: {
                labels: rows.map((row) => row.name),
                datasets: [{
                    data: rows.map((row) => row.value),
                    backgroundColor: rows.map((_, index) => index < 3 ? "#0f9b8e" : "#9ed3cd"),
                    borderRadius: 6,
                    barThickness: 12,
                }],
            },
            options: {
                ...baseBar(true),
                indexAxis: "y",
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const row = rows[ctx.dataIndex];
                                return `${row.value} 款 · 平均评分 ${row.avg_review_score}`;
                            },
                        },
                    },
                },
            },
        }, card);
    }

    function buildPriceRank(card) {
        const rows = DATA.price_rank || [];
        const canvas = document.getElementById("priceRankChart");
        const points = rows.map((row) => ({ x: row.price, y: row.rank, title: row.title, discount: row.discount }));
        mount("priceRank", canvas, {
            type: "scatter",
            data: {
                datasets: [{
                    data: points,
                    backgroundColor: points.map((point) => point.discount >= 50 ? "rgba(239,111,92,0.78)" : "rgba(15,155,142,0.72)"),
                    borderColor: points.map((point) => point.discount >= 50 ? "#d95645" : "#087a72"),
                    borderWidth: 1,
                    pointRadius: points.map((point) => 4 + Math.min(10, point.discount / 10)),
                    pointHoverRadius: points.map((point) => 7 + Math.min(10, point.discount / 10)),
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: { duration: duration(900), easing: "easeOutQuart" },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            title: (items) => points[items[0].dataIndex].title,
                            label: (ctx) => {
                                const point = points[ctx.dataIndex];
                                return `榜单 #${point.rank} · ¥${point.price.toFixed(2)}${point.discount ? " · -" + point.discount + "%" : ""}`;
                            },
                        },
                    },
                },
                scales: {
                    x: { title: { display: true, text: "价格（元）", font: { size: 9 } }, grid: { color: "rgba(225,232,239,0.7)" }, ticks: { font: { size: 9 } } },
                    y: { reverse: true, title: { display: true, text: "榜单排名", font: { size: 9 } }, grid: { color: "rgba(225,232,239,0.7)" }, ticks: { font: { size: 9 }, precision: 0 } },
                },
            },
        }, card);
    }

    const builders = {
        genre: buildGenre,
        price: buildPrice,
        tag: buildTag,
        discount: buildDiscount,
        region: buildRegion,
        sentiment: buildSentiment,
        timeline: buildTimeline,
        developer: buildDeveloper,
        priceRank: buildPriceRank,
    };

    const chartCards = Array.from(document.querySelectorAll("[data-chart]"));
    const buildCard = (card) => {
        const id = card.dataset.chart;
        if (id && builders[id] && !charts[id]) builders[id](card);
    };

    if (!motionOK) {
        // 后台/自动化窗口的 IntersectionObserver 回调可能不触发，直接一次画完。
        chartCards.forEach(buildCard);
    } else {
        const cardObserver = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (!entry.isIntersecting) return;
                buildCard(entry.target);
                cardObserver.unobserve(entry.target);
            });
        }, { threshold: 0.18, rootMargin: "0px 0px -30px 0px" });
        chartCards.forEach((card) => cardObserver.observe(card));
        // 内嵌浏览器可能暂停观察器回调；800ms 内一张图都没挂载时直接全部绘制。
        window.setTimeout(() => {
            if (document.querySelector(".chart-card.loaded")) return;
            motionOK = false;
            chartCards.forEach(buildCard);
        }, 800);
    }

    document.getElementById("replayCharts")?.addEventListener("click", () => {
        Object.values(charts).forEach((chart) => {
            chart.reset();
            chart.update();
        });
    });
})();
