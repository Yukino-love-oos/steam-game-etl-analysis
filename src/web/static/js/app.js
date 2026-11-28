/* 全局交互：入场揭示、数字滚动、筛选滑块与导航状态 */
(function () {
    "use strict";

    document.documentElement.classList.add("js");
    // 浏览器自动化/后台窗口没有焦点时，CSS 过渡与 requestAnimationFrame 可能被系统冻结；
    // 此时直接显示最终态，避免内容因为 0 透明度、计数停在 0 而看起来缺失。
    const motionOK = document.hasFocus() && new URLSearchParams(location.search).get("static") !== "1";
    if (!motionOK) document.documentElement.classList.add("no-motion");
    const renderCounterFinal = (node) => {
        const decimals = Number(node.dataset.decimals || 0);
        const suffix = node.dataset.suffix || "";
        node.textContent = Number(node.dataset.count || 0).toLocaleString("zh-CN", {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        }) + suffix;
    };

    const topbar = document.querySelector(".topbar");
    if (topbar) {
        const onScroll = () => topbar.classList.toggle("scrolled", window.scrollY > 8);
        onScroll();
        window.addEventListener("scroll", onScroll, { passive: true });
    }

    const revealItems = Array.from(document.querySelectorAll(".reveal, [data-reveal]"));
    if ("IntersectionObserver" in window && revealItems.length) {
        const observer = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (!entry.isIntersecting) return;
                entry.target.classList.add("is-visible");
                observer.unobserve(entry.target);
            });
        }, { threshold: 0.14, rootMargin: "0px 0px -40px 0px" });
        revealItems.forEach((item) => observer.observe(item));
        // 部分内嵌浏览器/后台标签会冻结 IntersectionObserver 回调；
        // 若首屏元素迟迟没有入场类，直接切到最终态，避免整页空白。
        window.setTimeout(() => {
            if (document.querySelector(".reveal.is-visible")) return;
            document.documentElement.classList.add("no-motion");
            revealItems.forEach((item) => item.classList.add("is-visible"));
            document.querySelectorAll("[data-count]").forEach(renderCounterFinal);
        }, 500);
    } else {
        revealItems.forEach((item) => item.classList.add("is-visible"));
    }

    const counters = Array.from(document.querySelectorAll("[data-count]"));
    if (counters.length) {
        const render = (node, value) => {
            const decimals = Number(node.dataset.decimals || 0);
            const suffix = node.dataset.suffix || "";
            node.textContent = value.toLocaleString("zh-CN", {
                minimumFractionDigits: decimals,
                maximumFractionDigits: decimals,
            }) + suffix;
        };
        const animate = (node) => {
            const target = Number(node.dataset.count || 0);
            const duration = 900;
            const start = performance.now();
            const tick = (now) => {
                const progress = Math.min(1, (now - start) / duration);
                const eased = 1 - Math.pow(1 - progress, 3);
                render(node, target * eased);
                if (progress < 1) requestAnimationFrame(tick);
                else render(node, target);
            };
            requestAnimationFrame(tick);
        };
        const showFinal = (node) => render(node, Number(node.dataset.count || 0));
        if (!motionOK) {
            counters.forEach(showFinal);
        } else if ("IntersectionObserver" in window) {
            const counterObserver = new IntersectionObserver((entries) => {
                entries.forEach((entry) => {
                    if (!entry.isIntersecting) return;
                    animate(entry.target);
                    counterObserver.unobserve(entry.target);
                });
            }, { threshold: 0.5 });
            counters.forEach((node) => counterObserver.observe(node));
        } else {
            counters.forEach(animate);
        }
    }

    document.querySelectorAll("[data-range]").forEach((range) => {
        const output = document.querySelector(range.dataset.range);
        if (!output) return;
        const sync = () => {
            output.textContent = "¥" + Number(range.value).toLocaleString("zh-CN");
        };
        range.addEventListener("input", sync);
        sync();
    });

    document.querySelectorAll(".quick-chip").forEach((chip) => {
        chip.addEventListener("click", () => {
            const target = document.querySelector(chip.dataset.target || "");
            if (!target) return;
            if (target.tagName === "SELECT") {
                target.value = chip.dataset.value || "";
                target.form?.requestSubmit?.();
            }
        });
    });
})();
