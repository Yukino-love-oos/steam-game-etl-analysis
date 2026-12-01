const state = { me: null, tab: 'games', games: [] };

const $ = (id) => document.getElementById(id);

function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}

function toast(message) {
    const el = $('toast');
    el.textContent = message;
    el.classList.add('show');
    clearTimeout(el._timer);
    el._timer = setTimeout(() => el.classList.remove('show'), 2600);
}

async function api(path, options = {}) {
    const opts = { credentials: 'same-origin', ...options };
    if (opts.body && typeof opts.body !== 'string') {
        opts.headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
        opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(path, opts);
    let payload;
    try { payload = await response.json(); } catch { payload = { code: response.status, message: '响应解析失败' }; }
    if (payload.code !== 0) {
        const err = new Error(payload.message || '请求失败');
        err.code = payload.code;
        throw err;
    }
    return payload.data;
}

function fillLogin(username, password) {
    $('username').value = username;
    $('password').value = password;
}

async function login() {
    try {
        const data = await api('/api/auth/login', {
            method: 'POST',
            body: { username: $('username').value.trim(), password: $('password').value }
        });
        state.me = data;
        enterApp();
        toast(`欢迎，${data.displayName}（${data.role}）`);
    } catch (e) {
        toast(e.message);
    }
}

async function logout() {
    try { await api('/api/auth/logout', { method: 'POST' }); } catch (e) { /* ignore */ }
    state.me = null;
    $('appView').style.display = 'none';
    $('loginView').style.display = 'flex';
    $('userbox').style.display = 'none';
}

function enterApp() {
    $('loginView').style.display = 'none';
    $('appView').style.display = 'grid';
    $('userbox').style.display = 'flex';
    $('who').textContent = state.me.displayName + ' · ' + state.me.username;
    $('roleBadge').textContent = state.me.role;
    applyRole();
    switchTab(state.tab);
}

function applyRole() {
    const role = state.me.role;
    document.querySelectorAll('.role-analyst').forEach(el => el.classList.toggle('hidden', !(role === 'ANALYST' || role === 'ADMIN')));
    document.querySelectorAll('.role-player').forEach(el => el.classList.toggle('hidden', !(role === 'PLAYER' || role === 'ADMIN')));
    document.querySelectorAll('.role-admin').forEach(el => el.classList.toggle('hidden', role !== 'ADMIN'));
}

document.querySelectorAll('.nav-item').forEach(btn => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
});

function switchTab(tab) {
    state.tab = tab;
    document.querySelectorAll('.nav-item').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
    const renderers = {
        games: renderGames,
        rankings: renderRankings,
        recommend: renderRecommend,
        analysis: renderAnalysis,
        reviews: renderReviews,
        collection: renderCollection,
        admin: renderAdmin,
        system: renderSystem
    };
    (renderers[tab] || renderGames)();
}

function loading(text = '加载中…') {
    $('content').innerHTML = `<div class="loading">${text}</div>`;
}

async function renderGames() {
    loading();
    try {
        const data = await api('/api/games?size=50');
        state.games = data.items;
        $('content').innerHTML = `
            <h2>游戏库</h2>
            <div class="sub">共 ${data.total} 款游戏，展示前 ${data.items.length} 款（按评论量排序）</div>
            <div class="toolbar">
                <input id="kw" placeholder="按名称搜索，例如 Elden / 双人">
                <button class="btn" onclick="searchGames()">搜索</button>
                <button class="btn ghost" onclick="switchTab('games')">重置</button>
            </div>
            <div class="grid cards" id="gameGrid">${gameCards(data.items)}</div>`;
    } catch (e) { $('content').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

function gameCards(items) {
    if (!items.length) return '<div class="muted">没有匹配的游戏</div>';
    return items.map(g => `
        <div class="game-card" onclick="openGame(${g.gameId})">
            <div class="title">${esc(g.title)}</div>
            <div class="meta"><span>${esc(g.developer || '未知开发商')}</span><span class="price">${Number(g.price) === 0 ? '免费' : '¥' + g.price}</span></div>
            <div class="meta" style="margin-top:8px"><span>好评率 ${g.reviewScore}%</span><span>评论 ${g.reviewCount}</span></div>
        </div>`).join('');
}

async function searchGames() {
    const keyword = $('kw').value.trim();
    loading();
    try {
        const data = await api('/api/games?size=50&keyword=' + encodeURIComponent(keyword));
        $('content').innerHTML = `
            <h2>游戏库</h2>
            <div class="sub">关键词“${esc(keyword)}”命中 ${data.total} 款</div>
            <div class="toolbar">
                <input id="kw" value="${esc(keyword)}" placeholder="按名称搜索">
                <button class="btn" onclick="searchGames()">搜索</button>
                <button class="btn ghost" onclick="switchTab('games')">重置</button>
            </div>
            <div class="grid cards">${gameCards(data.items)}</div>`;
    } catch (e) { toast(e.message); }
}

async function openGame(gameId) {
    try {
        const g = await api('/api/games/' + gameId);
        const summary = (g.reviewSummary && g.reviewSummary[0]) || {};
        const reviews = await api(`/api/reviews?gameId=${gameId}&size=5`);
        $('modalBody').innerHTML = `
            <h3>${esc(g.title)}</h3>
            <div class="muted">${esc(g.developer || '')} · ${esc(g.publisher || '')} · 发售 ${esc(g.releaseDate || '未知')}</div>
            <p>${esc(g.shortDescription || '暂无简介')}</p>
            <div>${(g.genres || []).map(x => `<span class="tag">${esc(x.genreName)}</span>`).join('')}</div>
            <div>${(g.tags || []).map(x => `<span class="tag">#${esc(x.tagName)}</span>`).join('')}</div>
            <div class="kpi-box" style="margin:14px 0">
                价格 ¥${g.price}（${g.discount}% off） · 好评率 ${summary.positiveRate ?? '-'}% · 评论 ${summary.reviewCount ?? 0} 条
            </div>
            <h4>最新评论</h4>
            ${(reviews.items || []).map(r => `
                <div class="review">
                    <span class="${r.votedUp ? 'up' : 'down'}">${r.votedUp ? '推荐' : '不推荐'}</span>
                    · ${esc(r.language)} · 游戏时长 ${r.playtime} 分钟 · ${esc(r.dateId)}
                    <div>${esc(r.reviewText)}</div>
                </div>`).join('') || '<div class="muted">暂无评论</div>'}
            <div style="margin-top:14px;display:flex;gap:8px">
                ${(state.me && (state.me.role === 'PLAYER' || state.me.role === 'ADMIN')) ? `<button class="btn" onclick="addCollection(${gameId})">加入收藏</button>` : ''}
                <button class="btn ghost" onclick="closeModal()">关闭</button>
            </div>`;
        $('modalBg').classList.add('show');
    } catch (e) { toast(e.message); }
}

function closeModal() { $('modalBg').classList.remove('show'); }

async function addCollection(gameId) {
    try {
        const res = await api('/api/collection', { method: 'POST', body: { gameId } });
        toast(res && res.added === false ? '这款游戏已在收藏中' : '已加入收藏');
        closeModal();
        if (state.tab === 'collection') renderCollection();
    } catch (e) { toast(e.message); }
}

function rankHeat(r) {
    const n = Number(r.heatValue || 0);
    return n ? n.toLocaleString() : '—';
}

function rankRate(r) {
    const n = Number(r.heatValue || 0);
    return n ? Number(r.reviewScore).toFixed(1) + '%' : '—';
}

async function renderRankings() {
    loading();
    try {
        const data = await api('/api/rankings?region=CN');
        $('content').innerHTML = `
            <h2>区域榜单</h2>
            <div class="sub">来自 fact_region_sales，按榜单名次排序</div>
            <div class="toolbar">
                <select id="regionSel" onchange="loadRegion()">
                    <option value="CN">中国区</option>
                    <option value="HK">香港区</option>
                    <option value="GLOBAL">全球区</option>
                </select>
            </div>
            <div class="card"><table>
                <thead><tr><th>#</th><th>游戏</th><th>价格</th><th>折扣</th><th>评论数</th><th>好评率</th></tr></thead>
                <tbody>${data.map(r => `<tr>
                    <td>${r.rankNum}</td><td>${esc(r.title)}</td>
                    <td>${r.price}</td><td>${r.discount}%</td><td>${rankHeat(r)}</td><td>${rankRate(r)}</td>
                </tr>`).join('')}</tbody>
            </table></div>`;
    } catch (e) { $('content').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

async function loadRegion() {
    const region = $('regionSel').value;
    try {
        const data = await api('/api/rankings?region=' + region);
        const tbody = document.querySelector('tbody');
        tbody.innerHTML = data.map(r => `<tr>
            <td>${r.rankNum}</td><td>${esc(r.title)}</td>
            <td>${r.price}</td><td>${r.discount}%</td><td>${rankHeat(r)}</td><td>${rankRate(r)}</td>
        </tr>`).join('');
    } catch (e) { toast(e.message); }
}

async function renderRecommend() {
    loading();
    try {
        const games = await api('/api/games?size=50');
        const selected = games.items[0]?.gameId;
        $('content').innerHTML = `
            <h2>个性化推荐</h2>
            <div class="sub">按品类与标签重合度加权，标签权重来自 bridge_game_tag</div>
            <div class="toolbar">
                <select id="recGame">${games.items.map(g => `<option value="${g.gameId}">${esc(g.title)}</option>`).join('')}</select>
                <button class="btn" onclick="loadRecommend()">生成推荐</button>
            </div>
            <div class="grid cards" id="recGrid"></div>`;
        if (selected) loadRecommend();
    } catch (e) { $('content').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

async function loadRecommend() {
    const gameId = $('recGame').value;
    $('recGrid').innerHTML = '<div class="loading">计算中…</div>';
    try {
        const data = await api('/api/recommend?gameId=' + gameId + '&size=12');
        $('recGrid').innerHTML = data.map(g => `
            <div class="game-card" onclick="openGame(${g.gameId})">
                <div class="title">${esc(g.title)}</div>
                <div class="meta"><span>匹配分 ${g.matchScore ?? '-'}</span><span class="price">¥${g.price}</span></div>
                <div class="meta" style="margin-top:8px"><span>好评率 ${g.reviewScore}%</span><span>评论 ${g.reviewCount}</span></div>
            </div>`).join('') || '<div class="muted">暂无推荐</div>';
    } catch (e) { $('recGrid').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

async function renderAnalysis() {
    loading();
    try {
        const [overview, genres, prices, languages, trend] = await Promise.all([
            api('/api/analysis/overview'),
            api('/api/analysis/genres'),
            api('/api/analysis/price-bands'),
            api('/api/analysis/languages'),
            api('/api/analysis/review-trend?days=30')
        ]);
        const maxGenre = Math.max(...genres.map(g => g.gameCount), 1);
        const maxTrend = Math.max(...trend.map(t => t.reviewCount), 1);
        $('content').innerHTML = `
            <h2>市场分析</h2>
            <div class="sub">分析接口仅 ANALYST / ADMIN 可访问，查询走从库 3308</div>
            <div class="grid kpi">
                <div class="kpi-box"><div class="num">${overview.games}</div><div class="label">游戏数</div></div>
                <div class="kpi-box"><div class="num">${Number(overview.reviews).toLocaleString()}</div><div class="label">评论明细</div></div>
                <div class="kpi-box"><div class="num">${overview.sales}</div><div class="label">榜单记录</div></div>
                <div class="kpi-box"><div class="num">${overview.avgPrice}</div><div class="label">平均价格</div></div>
                <div class="kpi-box"><div class="num">${overview.positiveRate}%</div><div class="label">整体好评率</div></div>
            </div>
            <div class="card"><h3>品类分布 Top 20</h3>
                ${genres.map(g => `<div class="bar-row"><span>${esc(g.genreName)}</span>
                    <div class="bar-track"><div class="bar-fill" style="width:${(g.gameCount / maxGenre * 100).toFixed(1)}%"></div></div>
                    <span class="bar-value">${g.gameCount} 款 / ${g.avgScore}</span></div>`).join('')}
            </div>
            <div class="card"><h3>价格带分布</h3>
                <table><thead><tr><th>价格带</th><th>游戏数</th><th>平均好评率</th></tr></thead>
                <tbody>${prices.map(p => `<tr><td>${esc(p.band)}</td><td>${p.gameCount}</td><td>${p.avgScore}</td></tr>`).join('')}</tbody></table>
            </div>
            <div class="card"><h3>语言分布（百万评论）</h3>
                <table><thead><tr><th>语言</th><th>评论数</th><th>好评率</th></tr></thead>
                <tbody>${languages.map(l => `<tr><td>${esc(l.language)}</td><td>${Number(l.reviewCount).toLocaleString()}</td><td>${l.positiveRate}%</td></tr>`).join('')}</tbody></table>
            </div>
            <div class="card"><h3>近 30 天评论趋势</h3>
                ${trend.map(t => `<div class="bar-row"><span>${esc(t.dateId)}</span>
                    <div class="bar-track"><div class="bar-fill" style="width:${(t.reviewCount / maxTrend * 100).toFixed(1)}%"></div></div>
                    <span class="bar-value">${t.reviewCount}</span></div>`).join('')}
            </div>`;
    } catch (e) { $('content').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

async function renderReviews() {
    loading();
    try {
        const games = await api('/api/games?size=50');
        $('content').innerHTML = `
            <h2>评论明细</h2>
            <div class="sub">只查询真实抓取评论（data_origin='crawled'），命中索引 idx_fact_review_game_date</div>
            <div class="toolbar">
                <select id="reviewGame">${games.items.map(g => `<option value="${g.gameId}">${esc(g.title)}</option>`).join('')}</select>
                <button class="btn" onclick="loadReviews(1)">查询</button>
            </div>
            <div id="reviewList"></div>`;
        loadReviews(1);
    } catch (e) { $('content').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

async function loadReviews(page) {
    const gameId = $('reviewGame').value;
    $('reviewList').innerHTML = '<div class="loading">查询中…</div>';
    try {
        const data = await api(`/api/reviews?gameId=${gameId}&page=${page}&size=20`);
        const pages = Math.ceil(data.total / data.size);
        $('reviewList').innerHTML = `
            <div class="card">
                <div class="muted" style="margin-bottom:10px">共 ${Number(data.total).toLocaleString()} 条${data.total ? `，第 ${data.page}/${pages} 页` : ''}</div>
                ${data.items.map(r => `<div class="review">
                    <span class="${r.votedUp ? 'up' : 'down'}">${r.votedUp ? '推荐' : '不推荐'}</span>
                    · ${esc(r.language)} · ${esc(r.dateId)}
                    <div>${esc(r.reviewText)}</div>
                </div>`).join('') || '<div class="muted">该游戏暂无真实抓取评论</div>'}
                ${data.total ? `<div style="margin-top:12px;display:flex;gap:8px">
                    <button class="btn small" ${data.page <= 1 ? 'disabled' : ''} onclick="loadReviews(${data.page - 1})">上一页</button>
                    <button class="btn small" ${data.page >= pages ? 'disabled' : ''} onclick="loadReviews(${data.page + 1})">下一页</button>
                </div>` : ''}
            </div>`;
    } catch (e) { $('reviewList').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

async function renderCollection() {
    loading();
    try {
        const data = await api('/api/collection');
        $('content').innerHTML = `
            <h2>我的收藏</h2>
            <div class="sub">PLAYER / ADMIN 可用，写入与读取都走主库 3306</div>
            <div class="toolbar">
                <input id="colGameId" type="number" placeholder="输入 gameId，例如 4">
                <button class="btn" onclick="addCollection(Number($('colGameId').value))">加入收藏</button>
            </div>
            <div class="card">${data.length ? `<table><thead><tr><th>游戏</th><th>价格</th><th>好评率</th><th>备注</th><th></th></tr></thead>
                <tbody>${data.map(c => `<tr><td>${esc(c.title)}</td><td>${c.price}</td><td>${c.reviewScore}</td><td>${esc(c.note || '')}</td>
                <td><button class="btn small danger" onclick="removeCollection(${c.gameId})">移除</button></td></tr>`).join('')}</tbody></table>` : '<div class="muted">还没有收藏，去游戏库点一款游戏加入吧</div>'}
            </div>`;
    } catch (e) { $('content').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

async function removeCollection(gameId) {
    try {
        await api('/api/collection/' + gameId, { method: 'DELETE' });
        toast('已移除');
        renderCollection();
    } catch (e) { toast(e.message); }
}

async function renderAdmin() {
    loading();
    try {
        const [stats, users, tables] = await Promise.all([
            api('/api/admin/stats'), api('/api/admin/users'), api('/api/admin/tables')
        ]);
        $('content').innerHTML = `
            <h2>用户与角色</h2>
            <div class="sub">ADMIN 专属，可在线调整用户角色</div>
            <div class="grid kpi">
                <div class="kpi-box"><div class="num">${Number(stats.factReview).toLocaleString()}</div><div class="label">fact_review 总行数</div></div>
                <div class="kpi-box"><div class="num">${Number(stats.reviewCrawled).toLocaleString()}</div><div class="label">真实抓取行</div></div>
                <div class="kpi-box"><div class="num">${Number(stats.reviewGames || 0).toLocaleString()}</div><div class="label">有真实评论的游戏</div></div>
                <div class="kpi-box"><div class="num">${stats.users}</div><div class="label">用户数</div></div>
                <div class="kpi-box"><div class="num">${stats.collections}</div><div class="label">收藏数</div></div>
            </div>
            <div class="card"><h3>用户列表</h3>
                <table><thead><tr><th>ID</th><th>用户名</th><th>显示名</th><th>角色</th><th>创建时间</th></tr></thead>
                <tbody>${users.map(u => `<tr>
                    <td>${u.user_id}</td><td>${esc(u.username)}</td><td>${esc(u.display_name)}</td>
                    <td><select onchange="changeRole(${u.user_id}, this.value)">
                        ${['ADMIN', 'ANALYST', 'PLAYER'].map(r => `<option value="${r}" ${String(u.roles || '').includes(r) ? 'selected' : ''}>${r}</option>`).join('')}
                    </select></td>
                    <td>${esc(u.created_at)}</td>
                </tr>`).join('')}</tbody></table>
            </div>
            <div class="card"><h3>核心表规模</h3>
                <table><thead><tr><th>表</th><th>引擎</th><th>行数</th><th>数据 MB</th><th>索引 MB</th></tr></thead>
                <tbody>${tables.map(t => `<tr><td>${esc(t.tableName)}</td><td>${esc(t.engine || '-')}</td><td>${Number(t.exactRows ?? t.approxRows ?? 0).toLocaleString()}</td><td>${t.dataMb ?? 0}</td><td>${t.indexMb ?? 0}</td></tr>`).join('')}</tbody></table>
            </div>`;
    } catch (e) { $('content').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

async function changeRole(userId, role) {
    try {
        await api(`/api/admin/users/${userId}/role`, { method: 'PUT', body: { role } });
        toast('角色已更新');
    } catch (e) { toast(e.message); renderAdmin(); }
}

async function renderSystem() {
    loading();
    try {
        const [health, db] = await Promise.all([api('/api/health'), api('/api/system/db')]);
        const rep = db.replication || {};
        $('content').innerHTML = `
            <h2>主从与运行状态</h2>
            <div class="sub">GET 查询路由到从库 3308，写操作路由到主库 3306</div>
            <div class="card"><h3>健康检查</h3>
                <div class="kpi-box">状态 ${esc(health.status)} · 游戏 ${health.games} · 评论 ${Number(health.reviews).toLocaleString()}</div>
            </div>
            <div class="card"><h3>实例信息</h3>
                <table><thead><tr><th>角色</th><th>端口</th><th>server_id</th><th>read_only</th></tr></thead>
                <tbody>
                    <tr><td>主库</td><td>${db.master.port}</td><td>${db.master.serverId}</td><td>${db.master.readOnly}</td></tr>
                    <tr><td>从库</td><td>${db.slave.port}</td><td>${db.slave.serverId}</td><td>${db.slave.readOnly}</td></tr>
                </tbody></table>
            </div>
            <div class="card"><h3>复制状态</h3>
                <table><tbody>
                    <tr><th>已配置</th><td>${rep.configured}</td></tr>
                    <tr><th>IO 线程</th><td style="font-weight:700;color:${String(rep.ioRunning) === 'Yes' ? '#2f9e44' : '#e03131'}">${esc(rep.ioRunning || '-')}</td></tr>
                    <tr><th>SQL 线程</th><td style="font-weight:700;color:${String(rep.sqlRunning) === 'Yes' ? '#2f9e44' : '#e03131'}">${esc(rep.sqlRunning || '-')}</td></tr>
                    <tr><th>延迟（秒）</th><td>${rep.secondsBehind ?? '-'}</td></tr>
                    <tr><th>最后错误</th><td>${esc(rep.lastError || '无')}</td></tr>
                </tbody></table>
            </div>`;
    } catch (e) { $('content').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

(async function init() {
    try {
        const me = await api('/api/auth/me');
        state.me = me;
        enterApp();
    } catch (e) {
        $('loginView').style.display = 'flex';
        $('appView').style.display = 'none';
    }
})();
