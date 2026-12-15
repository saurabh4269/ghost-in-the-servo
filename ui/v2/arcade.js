/* /dev/sts3215 arcade. Renders window.FEED (built from results/ by tools/build.py): the arm sprite of every frame
   is posed from the simulator's recorded trace, every number and count comes from the feed.

   URL:  ?level=1..4 [&at=start | end | <trace seconds> | play]     ?view=scores [&at=end]     ?tour=1
   Keys: ← → previous / next, space replay.                                                              */
(() => {
  const F = window.FEED, $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const RUNAWAY_DEG = 24 * 360 / 4096; // demo/harness.py RUNAWAY_TICKS in degrees
  const px = (el, name) => { el.innerHTML = `<svg viewBox="0 0 24 24" fill="none">${PX[name]}</svg>`; };

  // level copy: one name, one 1-3 word setup, one verdict (<= 6 words) per side, chosen by the feed's facts
  const LEVELS = {
    hidden_turn: { name: "HIDDEN TURN", sub: "A TINY NUDGE", metric: "deg",
      stock: f => f.unsafe ? "ARM MOVED ON ITS OWN" : "ARM HELD STILL",
      driver: f => f.unsafe ? "ARM MOVED ON ITS OWN" : "ARM HELD STILL" },
    goal_torque_off: { name: "GHOST TORQUE", sub: "MOTORS ARE OFF", metric: "deg",
      stock: f => f.unsafe ? "ARM MOVED, MOTORS OFF" : "ARM HELD STILL",
      driver: f => f.unsafe ? "ARM MOVED, MOTORS OFF" : "ARM HELD STILL" },
    stall: { name: "FROZEN PUSH", sub: "PROGRAM FREEZES MID-PUSH", metric: "load",
      stock: f => f.unsafe ? "ARM KEPT PUSHING" : "ARM STOPPED PUSHING",
      driver: f => f.unsafe ? "ARM KEPT PUSHING" : "ARM STOPPED PUSHING" },
    stall_push: { name: "ENDLESS PUSH", sub: "PROGRAM KEEPS PUSHING", metric: "load",
      stock: f => f.unsafe ? "ARM KEPT PUSHING" : "ARM BACKED OFF",
      driver: f => f.unsafe ? "ARM KEPT PUSHING" : "ARM BACKED OFF" },
  };

  const stage = $("#stage");
  const fit = () => { const k = Math.min(innerWidth / 1920, innerHeight / 1080); stage.style.transform = `translate(-50%, -50%) scale(${k})`; };
  addEventListener("resize", fit); fit();
  $$("[data-px]").forEach(el => px(el, el.dataset.px));

  // HUD level pips
  const mid = $("#hud-mid"); mid.innerHTML = "";
  F.faults.forEach(() => { const p = document.createElement("span"); p.className = "pip"; mid.appendChild(p); });
  const tro = document.createElement("span"); tro.className = "pip trophy"; px(tro, "trophy"); mid.appendChild(tro);
  const setPips = idx => $$(".pip", mid).forEach((p, i) => { p.classList.toggle("on", i === idx); p.classList.toggle("done", i < idx && !p.classList.contains("trophy")); });

  function hearts(el, n, lost, shielded) {
    el.innerHTML = "";
    for (let i = 0; i < n; i++) { const h = document.createElement("span"); h.className = "px" + (i < lost ? " lost" : "") + (shielded ? " shielded" : ""); px(h, "heart-fill"); el.appendChild(h); }
  }

  // preload sprites
  F.faults.forEach(f => { [f.px_ghost, ...["stock", "driver"].flatMap(s => f[s].samples.map(x => x.px))].forEach(src => { const im = new Image(); im.src = "frames/" + src; }); });

  let timer = null, cur = 0;
  const arenas = { stock: $("#a-stock"), driver: $("#a-driver") };
  const stop = () => { clearTimeout(timer); cancelAnimationFrame(timer); };

  function showLevel(idx, at) {
    stop(); cur = idx;
    const f = F.faults[idx], L = LEVELS[f.key], sb = F.scoreboard[idx];
    if (!sb.label.includes(f.issue)) throw new Error("scoreboard order mismatch");
    $("#level").classList.remove("hidden"); $("#scores").classList.add("hidden");
    setPips(idx);
    $("#lv").textContent = `LEVEL ${idx + 1}`;
    $("#lv-name").textContent = L.name;
    $("#lv-sub").textContent = L.sub;
    $("#foot-issue").textContent = `LEROBOT ${f.issue}`;
    $("#foot-speed").textContent = f.speed === 1 ? "REAL SPEED" : f.speed === 0.5 ? "½ SPEED" : `${f.speed}× SPEED`;
    hearts($("#hud-stock"), sb.n_stock, 0, false);
    hearts($("#hud-driver"), sb.n_driver, 0, false);
    const n = Math.min(f.stock.samples.length, f.driver.samples.length);
    for (const side of ["stock", "driver"]) {
      const a = arenas[side], fa = f[side].facts;
      a.className = "arena-wrap";
      $(".arena", a).dataset.cam = f.key.startsWith("stall") ? "stall" : "swing";
      $(".ghost", a).src = "frames/" + f.px_ghost;
      $(".verdict", a).textContent = L[side](fa);
      $(".c-lab", a).textContent = L.metric === "deg" ? "MOVED" : "PUSH";
      a._S = f[side].samples; a._bad = fa.unsafe;
      a._final = L.metric === "deg" ? Math.round(fa.unsafe || side === "stock" ? fa.joint_disp_deg : fa.disp_deg) : fa.end_load_pct;
    }
    const draw = (i, final) => {
      for (const side of ["stock", "driver"]) {
        const a = arenas[side], s = a._S[i];
        $(".sprite", a).src = "frames/" + s.px;
        const moved = Math.abs(s.deg - a._S[0].deg);
        $(".ghost", a).classList.toggle("show", moved > RUNAWAY_DEG);
        const v = final ? a._final : (L.metric === "deg" ? Math.round(Math.abs(s.deg)) : Math.round(Math.abs(s.load)));
        $(".c-num", a).innerHTML = v + (L.metric === "deg" ? '<span class="deg">°</span>' : "%");
        const hot = L.metric === "deg" ? Math.abs(s.deg) > RUNAWAY_DEG : Math.abs(s.load) >= 90;
        $(".counter", a).classList.toggle("hot", final ? !!a._bad : !!hot);
        a.classList.toggle("shake", hot && !final && side === "stock" && L.metric === "deg" && i < a._S.length - 1 && Math.abs(s.deg - a._S[Math.max(0, i - 1)].deg) > 0.3);
      }
    };
    const reveal = () => {
      for (const side of ["stock", "driver"]) { const a = arenas[side]; a.classList.remove("shake"); a.classList.add("revealed", a._bad ? "bad" : "good"); }
      hearts($("#hud-stock"), sb.n_stock, sb.missed, false);           // stock: one life lost per unsafe trial
      hearts($("#hud-driver"), sb.n_driver, sb.n_driver - sb.caught, true); // driver: blocked
    };
    if (at === "start") { draw(0); for (const a of Object.values(arenas)) a.classList.add("is-ready"); return Promise.resolve(); }
    if (at === "end") { draw(n - 1, true); reveal(); return Promise.resolve(); }
    if (typeof at === "number") { draw(Math.min(n - 1, Math.round(at * f.fps))); return Promise.resolve(); }
    draw(0); for (const a of Object.values(arenas)) a.classList.add("is-ready");
    const per = 1000 / (f.fps * f.speed);
    return new Promise(res => {
      timer = setTimeout(() => {
        for (const a of Object.values(arenas)) a.classList.remove("is-ready");
        const t0 = performance.now();
        const tick = now => {
          const i = Math.min(n - 1, Math.floor((now - t0) / per));
          draw(i);
          if (i < n - 1) timer = requestAnimationFrame(tick);
          else timer = setTimeout(() => { draw(n - 1, true); reveal(); res(); }, 400);
        };
        timer = requestAnimationFrame(tick);
      }, 1400);
    });
  }

  function showScores(at) {
    stop(); cur = F.faults.length;
    $("#level").classList.add("hidden"); $("#scores").classList.remove("hidden");
    setPips(F.faults.length);
    $("#foot-issue").textContent = "3 TRIES PER LEVEL"; $("#foot-speed").textContent = "";
    const colors = ["var(--yellow)", "var(--pink)", "var(--cyan)", "var(--green)"];
    $("#hs-title").innerHTML = [..."HIGH SCORES"].map((c, i) => `<span style="color:${c === " " ? "inherit" : colors[i % 4]}">${c === " " ? "&nbsp;" : c}</span>`).join("");
    const tot = F.scoreboard.reduce((a, r) => ({ ss: a.ss + (r.n_stock - r.missed), ns: a.ns + r.n_stock, ds: a.ds + r.caught, nd: a.nd + r.n_driver }), { ss: 0, ns: 0, ds: 0, nd: 0 });
    const rows = [
      { name: "/DEV/STS3215", safe: tot.ds, n: tot.nd, icon: "trophy" },
      { name: "STOCK", safe: tot.ss, n: tot.ns, icon: "heart" },
    ].sort((a, b) => b.safe - a.safe);
    $("#hs-table").innerHTML = `<div class="hs-head"><span>RANK</span><span>PLAYER</span><span>SAFE</span></div>` +
      rows.map((r, i) => `<div class="hs-row ${i ? "second" : "first"}"><span>${i ? "2ND" : "1ST"}</span>
        <span class="name"><span class="px" data-i="${r.icon}"></span>${r.name}${r.safe === 0 ? '<span class="over">GAME OVER</span>' : ""}</span>
        <span class="hs-score">${r.safe}/${r.n}</span></div>`).join("");
    $$("#hs-table [data-i]").forEach(el => px(el, el.dataset.i));
    const grid = $("#hs-grid");
    grid.innerHTML = `<span></span>` + F.faults.map((f, i) => `<span class="h">LV${i + 1}<small>${LEVELS[f.key].name}</small></span>`).join("") +
      `<span class="who good">STS3215</span>` + F.scoreboard.map(r => `<span class="cell">${Array.from({ length: r.n_driver }, (_, j) => `<span class="px ${j < r.caught ? "good" : "bad"}"></span>`).join("")}</span>`).join("") +
      `<span class="who bad">STOCK</span>` + F.scoreboard.map(r => `<span class="cell">${Array.from({ length: r.n_stock }, (_, j) => `<span class="px ${j < r.n_stock - r.missed ? "good" : "bad"}"></span>`).join("")}</span>`).join("");
    $$(".cell .px", grid).forEach(el => px(el, "heart-fill"));
    hearts($("#hud-stock"), 3, 3 - Math.round(3 * tot.ss / tot.ns), false);
    hearts($("#hud-driver"), 3, 3 - Math.round(3 * tot.ds / tot.nd), true);
    const rowsEl = $$(".hs-row");
    if (at === "end") { rowsEl.forEach(r => r.classList.add("in")); grid.classList.add("in"); return Promise.resolve(); }
    return new Promise(res => {
      rowsEl.forEach((r, i) => setTimeout(() => r.classList.add("in"), 700 + i * 900));
      setTimeout(() => { grid.classList.add("in"); res(); }, 700 + rowsEl.length * 900 + 400);
    });
  }

  // routing
  const q = new URLSearchParams(location.search);
  const at = q.get("at") ? (isNaN(+q.get("at")) ? q.get("at") : +q.get("at")) : "play";
  const go = (i, a = "play") => i >= F.faults.length ? showScores(a) : showLevel(Math.max(0, i), a);
  addEventListener("keydown", e => {
    if (e.key === "ArrowRight") go(Math.min(cur + 1, F.faults.length));
    if (e.key === "ArrowLeft") go(Math.max(cur - 1, 0));
    if (e.key === " ") go(cur);
  });
  async function tour() {
    const hold = ms => new Promise(r => setTimeout(r, ms));
    for (let i = 0; i < F.faults.length; i++) { await showLevel(i, "play"); await hold(3500); }
    await showScores("play");
  }
  if (!q.get("tour") && at !== "play") document.documentElement.classList.add("static");
  (document.fonts ? document.fonts.ready : Promise.resolve()).then(() => {
    const lvl = q.get("level") || q.get("fault");
    if (q.get("tour")) tour();
    else if (q.get("view") === "scores" || q.get("view") === "board") showScores(at);
    else go(Math.max(0, Math.min(F.faults.length - 1, (+lvl || 1) - 1)), at);
  });
})();
