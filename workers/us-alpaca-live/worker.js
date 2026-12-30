/**
 * Read-Only Live 6-Account Alpaca Paper Proxy Worker (`us-alpaca-live`)
 *
 * TRIPLE PHYSICAL SAFETY LOCKS:
 *   1. Strictly GET-only: zero POST/PUT/PATCH/DELETE code; cannot submit or cancel orders.
 *   2. Hardcoded to https://paper-api.alpaca.markets (never touches live trading endpoints).
 *   3. Enforces Alpaca Paper key prefix ("PK"); rejects any non-paper key immediately.
 *
 * Secrets (configured ONLY in Cloudflare Dashboard -> Settings -> Variables and Secrets):
 *   - ALPACA_PAPER_ACCT1_KEY / ALPACA_PAPER_ACCT1_SECRET  (or ALPACA_PAPER_API_KEY / ALPACA_PAPER_SECRET_KEY)
 *   - ALPACA_PAPER_ACCT2_KEY / ALPACA_PAPER_ACCT2_SECRET
 *   - ALPACA_PAPER_ACCT3_KEY / ALPACA_PAPER_ACCT3_SECRET
 *   - ALPACA_PAPER_ACCT4_KEY / ALPACA_PAPER_ACCT4_SECRET
 *   - ALPACA_PAPER_ACCT5_KEY / ALPACA_PAPER_ACCT5_SECRET
 *   - ALPACA_PAPER_ACCT6_KEY / ALPACA_PAPER_ACCT6_SECRET
 */

const PAPER_BASE = "https://paper-api.alpaca.markets";
const CASH_PROXY_ETFS = new Set(["SHY", "SGOV", "BIL", "SHV"]);
const DEFENSIVE_ETFS = new Set(["BIL", "SHY", "SGOV", "IEF", "TIP", "UUP", "TLT", "GLD", "SPY", "QQQ", "MDY", "IWM", "RSP", "DBC", "VIXM", "BTAL", "XLP", "XLU"]);

const ACCOUNT_SPECS = [
  {
    slot: "ACCT1_X16_THERM_LIVE",
    slot_num: 1,
    school_id: "OURS_X16_THERM_LIVE",
    name_zh: "⚔️ 现役冻结量化 · X16_THERM",
    cadence_zh: "每日盘后 5 因子风控",
    key_vars: ["ALPACA_PAPER_ACCT1_KEY", "ALPACA_PAPER_API_KEY"],
    sec_vars: ["ALPACA_PAPER_ACCT1_SECRET", "ALPACA_PAPER_SECRET_KEY"],
    initial_equity_usd: 50000.0,
    is_frozen: true,
  },
  {
    slot: "ACCT2_LYNCH_GARP",
    slot_num: 2,
    school_id: "SCHOOL_LYNCH_GARP_GROWTH",
    name_zh: "🚀 林奇 / 欧奈尔 GARP 成长 Top-15",
    cadence_zh: "月度调仓 (≥25天)",
    key_vars: ["ALPACA_PAPER_ACCT2_KEY", "ALPACA_PAPER_ACCT2_API_KEY"],
    sec_vars: ["ALPACA_PAPER_ACCT2_SECRET", "ALPACA_PAPER_ACCT2_SECRET_KEY"],
    initial_equity_usd: 50000.0,
    is_frozen: false,
  },
  {
    slot: "ACCT3_MUNGER_CANNIBAL",
    slot_num: 3,
    school_id: "SCHOOL_SHAREHOLDER_CANNIBAL",
    name_zh: "🔥 芒格超级回购食人族 Top-20",
    cadence_zh: "季度低换手 (≥65天)",
    key_vars: ["ALPACA_PAPER_ACCT3_KEY", "ALPACA_PAPER_ACCT3_API_KEY"],
    sec_vars: ["ALPACA_PAPER_ACCT3_SECRET", "ALPACA_PAPER_ACCT3_SECRET_KEY"],
    initial_equity_usd: 50000.0,
    is_frozen: false,
  },
  {
    slot: "ACCT4_EW6_ALLWEATHER",
    slot_num: 4,
    school_id: "M95_EW6_VOLMGD_0PARAM_1X",
    name_zh: "🛡️ 零参数 1/6 波动率全天候",
    cadence_zh: "月度全天候再平衡 (≥25天)",
    key_vars: ["ALPACA_PAPER_ACCT4_KEY", "ALPACA_PAPER_ACCT4_API_KEY"],
    sec_vars: ["ALPACA_PAPER_ACCT4_SECRET", "ALPACA_PAPER_ACCT4_SECRET_KEY"],
    initial_equity_usd: 50000.0,
    is_frozen: false,
  },
  {
    slot: "ACCT5_MIN_CORR_ALPHA",
    slot_num: 5,
    school_id: "SCHOOL_MIN_CORR_ALPHA",
    name_zh: "🧬 马科维茨最小相关 15 强",
    cadence_zh: "月度去相关调仓 (≥25天)",
    key_vars: ["ALPACA_PAPER_ACCT5_KEY", "ALPACA_PAPER_ACCT5_API_KEY"],
    sec_vars: ["ALPACA_PAPER_ACCT5_SECRET", "ALPACA_PAPER_ACCT5_SECRET_KEY"],
    initial_equity_usd: 50000.0,
    is_frozen: false,
  },
  {
    slot: "ACCT6_GREENBLATT_MAGIC",
    slot_num: 6,
    school_id: "SCHOOL_GREENBLATT_MAGIC",
    name_zh: "🪄 格林布拉特神奇公式 Top-20",
    cadence_zh: "季度低换手 (≥65天)",
    key_vars: ["ALPACA_PAPER_ACCT6_KEY", "ALPACA_PAPER_ACCT6_API_KEY"],
    sec_vars: ["ALPACA_PAPER_ACCT6_SECRET", "ALPACA_PAPER_ACCT6_SECRET_KEY"],
    initial_equity_usd: 50000.0,
    is_frozen: false,
  },
];

function num(v, fallback = 0) {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}

function round2(v) {
  return Math.round(num(v, 0) * 100) / 100;
}

function resolveSecret(env, names) {
  for (const k of names) {
    const val = env && typeof env[k] === "string" ? env[k].trim() : "";
    if (val) return val;
  }
  return "";
}

function corsHeaders(request, env) {
  const origin = request.headers.get("Origin") || "";
  const allowedRaw = (env && env.ALLOWED_ORIGINS) || "https://wijouyang-lab.github.io";
  const allowedList = allowedRaw.split(",").map((s) => s.trim()).filter(Boolean);
  let allowOrigin = "https://wijouyang-lab.github.io";
  if (
    allowedList.includes(origin) ||
    origin.startsWith("http://localhost:") ||
    origin.startsWith("http://127.0.0.1:")
  ) {
    allowOrigin = origin;
  }
  return {
    "Access-Control-Allow-Origin": allowOrigin,
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Vary": "Origin",
  };
}

async function alpacaGet(path, apiKey, secretKey) {
  const resp = await fetch(`${PAPER_BASE}${path}`, {
    method: "GET",
    headers: {
      "APCA-API-KEY-ID": apiKey,
      "APCA-API-SECRET-KEY": secretKey,
      "Accept": "application/json",
    },
  });
  if (!resp.ok) {
    throw new Error(`Alpaca GET ${path} -> HTTP ${resp.status}`);
  }
  return resp.json();
}

function normalizeOrder(o) {
  return {
    order_id: String(o.id || ""),
    created_at: String(o.created_at || ""),
    filled_at: String(o.filled_at || ""),
    symbol: String(o.symbol || "").toUpperCase(),
    side: String(o.side || "").toUpperCase(),
    qty: Math.round(num(o.qty, 0)),
    filled_qty: Math.round(num(o.filled_qty, 0)),
    filled_avg_price: o.filled_avg_price != null ? round2(o.filled_avg_price) : null,
    order_type: String(o.type || "").toUpperCase(),
    limit_price: o.limit_price != null ? round2(o.limit_price) : null,
    stop_price: o.stop_price != null ? round2(o.stop_price) : null,
    time_in_force: String(o.time_in_force || "").toUpperCase(),
    status: String(o.status || "").toUpperCase(),
  };
}

async function fetchOneAccount(spec, env) {
  const apiKey = resolveSecret(env, spec.key_vars);
  const secretKey = resolveSecret(env, spec.sec_vars);
  if (!apiKey || !secretKey) {
    return {
      slot: spec.slot,
      slot_num: spec.slot_num,
      school_id: spec.school_id,
      name_zh: spec.name_zh,
      cadence_zh: spec.cadence_zh,
      status: "AWAITING_SECRETS",
      status_zh: "⏳ 待在 Cloudflare 填入 PK 密钥",
      expected_secrets: [spec.key_vars[0], spec.sec_vars[0]],
      account_id: null,
      equity_usd: null,
      cash_usd: null,
      buying_power_usd: null,
      return_pct: null,
      positions_count: 0,
      positions: [],
      open_orders: [],
      recent_orders: [],
    };
  }
  if (!apiKey.startsWith("PK")) {
    return {
      slot: spec.slot,
      slot_num: spec.slot_num,
      school_id: spec.school_id,
      name_zh: spec.name_zh,
      cadence_zh: spec.cadence_zh,
      status: "SAFETY_REJECTED",
      status_zh: "🚨 仅允许 PK 开头纸盘密钥",
      account_id: "BLOCKED",
      equity_usd: null,
      cash_usd: null,
      buying_power_usd: null,
      return_pct: null,
      positions_count: 0,
      positions: [],
      open_orders: [],
      recent_orders: [],
    };
  }

  try {
    const [acct, rawPos, rawOpen, rawRecent] = await Promise.all([
      alpacaGet("/v2/account", apiKey, secretKey),
      alpacaGet("/v2/positions", apiKey, secretKey),
      alpacaGet("/v2/orders?status=open&limit=100", apiKey, secretKey),
      alpacaGet("/v2/orders?status=all&limit=20&direction=desc", apiKey, secretKey),
    ]);

    const eq = num(acct.equity, 0);
    const cash = num(acct.cash, 0);
    const bp = num(acct.buying_power, 0);
    const initEq = spec.initial_equity_usd;
    const retPct = initEq > 0 ? round2((eq / initEq - 1) * 100) : 0;

    const openOrders = Array.isArray(rawOpen) ? rawOpen.map(normalizeOrder) : [];
    const recentOrders = Array.isArray(rawRecent) ? rawRecent.map(normalizeOrder) : [];

    // Map active GTC stop-loss orders by symbol
    const stopBySym = new Map();
    for (const o of openOrders) {
      if (o.side === "SELL" && o.order_type === "STOP" && o.stop_price > 0) {
        const prev = stopBySym.get(o.symbol);
        if (!prev || o.stop_price > prev) stopBySym.set(o.symbol, o.stop_price);
      }
    }

    const positions = (Array.isArray(rawPos) ? rawPos : [])
      .map((p) => {
        const sym = String(p.symbol || "").toUpperCase();
        const curPx = num(p.current_price, 0);
        const avgEntry = num(p.avg_entry_price, 0);
        const mv = num(p.market_value, 0);
        const openStop = stopBySym.has(sym) ? stopBySym.get(sym) : null;
        const stopCushion =
          openStop != null && curPx > 0 ? round2(((curPx - openStop) / curPx) * 100) : null;
        return {
          symbol: sym,
          qty: Math.round(num(p.qty, 0)),
          avg_entry_price: round2(avgEntry),
          current_price: round2(curPx),
          price: round2(curPx),
          market_value: round2(mv),
          weight_pct: eq > 0 ? round2((mv / eq) * 100) : 0,
          unrealized_pl: round2(num(p.unrealized_pl, 0)),
          unrealized_plpc: round2(num(p.unrealized_plpc, 0) * 100),
          unrealized_plpc_pct: round2(num(p.unrealized_plpc, 0) * 100),
          open_stop_price: openStop,
          stop_cushion_pct: stopCushion,
          is_cash_proxy: CASH_PROXY_ETFS.has(sym),
          is_etf: DEFENSIVE_ETFS.has(sym),
        };
      })
      .sort((a, b) => b.market_value - a.market_value);

    return {
      slot: spec.slot,
      slot_num: spec.slot_num,
      school_id: spec.school_id,
      name_zh: spec.name_zh,
      cadence_zh: spec.cadence_zh,
      status: spec.is_frozen ? "FROZEN_LIVE_BENCHMARK" : "CONNECTED_LIVE",
      status_zh: spec.is_frozen ? "🔒 1号主户实时直连" : "🟢 CF 实时直连",
      account_id: String(acct.account_number || acct.id || "PAPER"),
      initial_equity_usd: initEq,
      equity_usd: round2(eq),
      cash_usd: round2(cash),
      buying_power_usd: round2(bp),
      cash_pct: eq > 0 ? Math.round((cash / eq) * 1000) / 10 : 0,
      return_pct: retPct,
      positions_count: positions.length,
      positions,
      open_orders: openOrders,
      recent_orders: recentOrders.slice(0, 15),
    };
  } catch (err) {
    console.error(
      JSON.stringify({
        message: "account_fetch_error",
        slot: spec.slot,
        error: err instanceof Error ? err.message : String(err),
      })
    );
    return {
      slot: spec.slot,
      slot_num: spec.slot_num,
      school_id: spec.school_id,
      name_zh: spec.name_zh,
      cadence_zh: spec.cadence_zh,
      status: "FETCH_ERROR",
      status_zh: "⚠️ 拉取异常（已回退静态快照）",
      error: err instanceof Error ? err.message : String(err),
      account_id: null,
      equity_usd: null,
      cash_usd: null,
      buying_power_usd: null,
      return_pct: null,
      positions_count: 0,
      positions: [],
      open_orders: [],
      recent_orders: [],
    };
  }
}

export default {
  async fetch(request, env, ctx) {
    const cors = corsHeaders(request, env);
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors });
    }
    if (request.method !== "GET") {
      return new Response(JSON.stringify({ error: "Read-only GET endpoint" }), {
        status: 405,
        headers: { "Content-Type": "application/json", ...cors },
      });
    }

    const url = new URL(request.url);
    if (url.pathname === "/" || url.pathname === "/api/health") {
      const configured = ACCOUNT_SPECS.filter(
        (s) => resolveSecret(env, s.key_vars).startsWith("PK") && Boolean(resolveSecret(env, s.sec_vars))
      ).map((s) => s.slot_num);
      return new Response(
        JSON.stringify({
          ok: true,
          service: "us-alpaca-live",
          read_only: true,
          paper_only: true,
          configured_slots: configured,
          configured_count: configured.length,
          total_slots: ACCOUNT_SPECS.length,
          timestamp_utc: new Date().toISOString(),
        }),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": "no-store",
            ...cors,
          },
        }
      );
    }

    if (url.pathname === "/api/accounts") {
      const ttl = Math.max(10, Math.min(120, num(env.CACHE_TTL_SECONDS, 30)));
      const forceFresh = url.searchParams.get("fresh") === "1";
      const cacheKey = new Request("https://us-alpaca-live.internal/api/accounts", { method: "GET" });
      const cache = caches.default;

      if (!forceFresh) {
        const hit = await cache.match(cacheKey);
        if (hit) {
          const hitHeaders = new Headers(hit.headers);
          for (const [k, v] of Object.entries(cors)) hitHeaders.set(k, v);
          hitHeaders.set("X-CF-Cache", "HIT");
          return new Response(hit.body, { status: hit.status, headers: hitHeaders });
        }
      }

      // Check market clock using the first configured paper account
      let marketOpen = null;
      let nextOpen = null;
      let nextClose = null;
      for (const spec of ACCOUNT_SPECS) {
        const k = resolveSecret(env, spec.key_vars);
        const s = resolveSecret(env, spec.sec_vars);
        if (k.startsWith("PK") && s) {
          try {
            const clk = await alpacaGet("/v2/clock", k, s);
            marketOpen = Boolean(clk.is_open);
            nextOpen = clk.next_open || null;
            nextClose = clk.next_close || null;
          } catch (_) {
            // ignore clock error
          }
          break;
        }
      }

      const accounts = await Promise.all(ACCOUNT_SPECS.map((sp) => fetchOneAccount(sp, env)));
      const liveCount = accounts.filter(
        (a) => a.status === "CONNECTED_LIVE" || a.status === "FROZEN_LIVE_BENCHMARK"
      ).length;

      const body = JSON.stringify({
        schema: "cf_alpaca_live.v1",
        source: "cloudflare_worker_live",
        read_only: true,
        paper_only: true,
        generated_at: new Date().toISOString(),
        market_open: marketOpen,
        next_open: nextOpen,
        next_close: nextClose,
        cache_ttl_sec: ttl,
        live_count: liveCount,
        total_slots: ACCOUNT_SPECS.length,
        accounts,
      });

      console.log(
        JSON.stringify({
          message: "served_accounts",
          live_count: liveCount,
          market_open: marketOpen,
          fresh: forceFresh,
        })
      );

      const cacheResp = new Response(body, {
        status: 200,
        headers: {
          "Content-Type": "application/json; charset=utf-8",
          "Cache-Control": `public, max-age=${ttl}`,
          "X-CF-Cache": "MISS",
        },
      });
      ctx.waitUntil(cache.put(cacheKey, cacheResp.clone()));

      const clientHeaders = new Headers(cacheResp.headers);
      for (const [k, v] of Object.entries(cors)) clientHeaders.set(k, v);
      return new Response(body, { status: 200, headers: clientHeaders });
    }

    return new Response(JSON.stringify({ error: "Not found", endpoints: ["/api/health", "/api/accounts"] }), {
      status: 404,
      headers: { "Content-Type": "application/json", ...cors },
    });
  },
};
