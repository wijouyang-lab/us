import json, threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
import tempfile, os
ART = Path(os.environ.get("DASHBOARD_V3_ARTIFACTS", tempfile.gettempdir() + "/dashboard-v3"))

CORE = {
  "generated_at":"2026-11-30T05:00:00Z",
  "stocks":[{"ticker":"TEST","name":"Test Inc","bucket":"Core","status":"Active","current_price":10,
    "current_price_updated_at":"2026-11-30","final_score":70,"quant_score":60,"rsi":50,
    "recommendation_date":"2026-11-27","ai":{"industry_logic":""},"technical":{}}],
  "market":{"assets":[
    {"symbol":"^GSPC","name":"S&P 500","price":5000,"change_1d":1.2,"change_5d":2,"change_20d":3,
     "available":True,"price_kind":"daily_close_frozen","source":"test","last_bar_date":"2026-11-27","updated_at":"2026-11-30T05:00:00Z"},
    {"symbol":"^IXIC","name":"Nasdaq","price":16000,"change_1d":0.5,"available":True,"price_kind":"live","updated_at":"2026-11-30T05:00:00Z"},
    {"symbol":"^DJI","name":"Dow Jones","price":40000,"change_1d":-0.2,"available":True,"price_kind":"daily_close_frozen","updated_at":"2026-11-30T05:00:00Z"},
    {"symbol":"^VIX","name":"VIX","price":20,"change_1d":1,"available":True,"price_kind":"daily_close_frozen","updated_at":"2026-11-30T05:00:00Z"}]},
  "portfolio":{"asof":"2026-11-27","cash":50000,"stock_value":0,"total_equity":50000,"realized_pnl":0,
    "unrealized_pnl":0,"return_pct":0,"open_positions":0,"positions":[],"transactions":[],
    "exit_rules":{"early_stop_pct":-5}},
  "review":{"window_days":30,"as_of_us":"2026-11-30","core_closed_count":0,"core_open_count":0,
    "observation_closed_count":0,"observation_open_count":0,"actual_active_count":0},
  "history":[{"date":"2026-11-27","core_count":1,"observation_count":0}],
  "quant":{"status":"RESEARCH","data_availability":"PARTIAL","note":"test",
    "factor_lab":{"phase":1,"label":"Factor Library","status":"DATA_AVAILABLE","factor_count":8},
    "walk_forward":{"phase":5,"label":"Walk-Forward / OOS","status":"NOT_ENOUGH_DATA","window_count":0}},
  "options":[],
  "meta":{"ai_status":"AI_FAILED","ai_error":"test failure","ai_generated_at":None,
    "ai_cache_latest":"2026-10-26","ai_success":0,"ai_missing":1}
}
HEALTH = {
  "generated_at":"2026-11-30T05:00:00Z",
  "scan":{"status":"FAILED","last_run":"2026-11-27T14:00:00Z","last_error":"test failure"},
  "review":{"status":"SUCCESS","last_success":"2026-11-28T04:00:00Z"},
  "deepseek":{"status":"BLOCKED","model":"deepseek-flash","model_version":"DeepSeek-V4.1-Flash-1017","last_error":"DEEPSEEK_API_KEY not configured"},
  "market_data":{"status":"SUCCESS","updated_at":"2026-11-30T05:00:00Z"},
  "news":{"status":"UNKNOWN","updated_at":None},
  "quant":{"status":"DEGRADED","overall_status":"DEGRADED","walk_forward_window":0},
  "paper_trading":{"status":"STALE","updated_at":None},
  "ai":{"status":"FAILED","requested":1,"success":0,"missing":1,"last_error":"test failure"}
}
NEWS = {"generated_at":"2026-11-27T14:00:00Z","market_news":[{"headline":"Test news","source":"TEST","url":"https://example.com","datetime":1795784702}],"ticker_news":{}}
MI = {"generated_at":"2026-11-30T05:00:00Z","fear_greed":{"score":24,"rating":"extreme fear","subindicators":{"momentum":{"score":8}}},
      "fedwatch":{"next_meeting":"2026-12-09","current_target":"3.75%-4.00%","effr":3.88,"trade_date":"2026-11-27","probabilities":{"hold":1.6,"hike_25bp":98.4}}}
MACRO = {"generated_at":"2026-11-30T05:00:00Z","count":1,"ok":1,"items":[{"name":"Unemployment","value":4.1,"unit":"%","date":"2026-10-01"}]}
AI = {"generated_at":"2026-11-27T04:00:00Z","model":"deepseek-flash","summary":"Test commentary","sections":[{"title":"Test","text":"Test section"}]}
DIV = {"metadata":{"generated_at":"2026-11-04","scope":"TARGETED_SAMPLE","full_scan_status":"NOT_RUN","verified_event_count":1,"coverage_note":"test"},"events":[{"ticker":"TEST","event_type":"DECLARED","declared_per_share":1.0}]}
OVERSOLD = {"generated_at":"2026-11-27T14:00:00Z","asof":"2026-11-27","candidates":[{"ticker":"OS","name":"Oversold Inc","tag":"test","ref_price":10,"rsi":30,"stop_loss":9,"observe_until":"2026-12-07","reason":"test"}]}
DATA = {"dashboard_data.json":CORE,"system_health.json":HEALTH,"news_data.json":NEWS,"market_indicators.json":MI,
        "macro_indicators.json":MACRO,"market_ai_commentary.json":AI,"dividend_quality.json":DIV,"oversold_candidates.json":OVERSOLD}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)
    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_port}/index.html"
    httpd.shutdown()


@contextmanager
def page_for(browser, server, viewport={"width":1440,"height":1000}, fail_health=False, bad_news=False):
    ctx = browser.new_context(viewport=viewport)
    ctx.tracing.start(screenshots=True, snapshots=True, sources=True)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("PAGE:" + str(e)))
    def route(r):
        name = r.request.url.rsplit("/", 1)[-1].split("?")[0]
        if fail_health and name == "system_health.json":
            r.abort(); return
        if bad_news and name == "news_data.json":
            r.fulfill(status=200, content_type="application/json", body="not-json"); return
        if name in DATA:
            r.fulfill(status=200, content_type="application/json", body=json.dumps(DATA[name]))
        else:
            r.continue_()
    page.route("**/dashboard/data/*.json", route)
    try:
        yield page, errors
    except Exception:
        ART.mkdir(parents=True, exist_ok=True)
        try: page.screenshot(path=str(ART / "failure.png"), full_page=True)
        except Exception: pass
        try: ctx.tracing.stop(path=str(ART / "trace.zip"))
        except Exception: pass
        raise
    finally:
        ctx.close()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()


def test_five_nav_sections(browser, server):
    with page_for(browser, server) as (page, errors):
        page.goto(server, wait_until="domcontentloaded")
        assert page.locator("#overview h1").inner_text() == "Overview"
        for tab in ["markets", "portfolio", "opportunities", "research"]:
            page.locator(f'nav button[data-tab="{tab}"]').click()
            assert page.locator(f"#{tab} h1").count() == 1
        assert errors == []

def test_refresh_keeps_route(browser, server):
    with page_for(browser, server) as (page, _):
        page.goto(server + "#research", wait_until="domcontentloaded")
        page.wait_for_timeout(500)
        assert page.locator("#research h1").count() == 1
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(500)
        assert page.locator("#research h1").count() == 1

def test_mobile_no_horizontal_overflow(browser, server):
    with page_for(browser, server, {"width":390,"height":844}) as (page, _):
        page.goto(server, wait_until="domcontentloaded")
        page.wait_for_timeout(500)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")

def test_health_failure_does_not_blank_page(browser, server):
    with page_for(browser, server, fail_health=True) as (page, _):
        page.goto(server, wait_until="domcontentloaded")
        page.wait_for_timeout(500)
        assert page.locator("#overview h1").count() == 1
        assert page.locator(".errbox").count() >= 1

def test_invalid_json_is_isolated(browser, server):
    with page_for(browser, server, bad_news=True) as (page, _):
        page.goto(server, wait_until="domcontentloaded")
        page.wait_for_timeout(500)
        assert page.locator("#overview h1").count() == 1
        assert page.locator(".errbox").count() >= 1

def test_status_labels_are_real(browser, server):
    with page_for(browser, server) as (page, _):
        page.goto(server, wait_until="domcontentloaded")
        page.wait_for_timeout(500)
        text = page.locator("#overview").inner_text()
        for s in ["FAILED", "BLOCKED", "DEGRADED", "UNKNOWN"]:
            assert s in text

def test_empty_health_does_not_blank_page(browser, server):
    with page_for(browser, server) as (page, _):
        page.route("**/dashboard/data/system_health.json", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
        page.goto(server, wait_until="domcontentloaded")
        page.wait_for_timeout(400)
        assert page.locator("#overview h1").count() == 1
        assert "UNKNOWN" in page.locator("#overview").inner_text()

def test_missing_core_fields_do_not_crash(browser, server):
    with page_for(browser, server) as (page, _):
        page.route("**/dashboard/data/dashboard_data.json", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
        page.goto(server, wait_until="domcontentloaded")
        page.wait_for_timeout(400)
        assert page.locator("#overview h1").count() == 1
        assert page.locator("nav button").count() == 5

def test_no_evolve_or_clawsocket_ui(browser, server):
    with page_for(browser, server) as (page, _):
        page.goto(server, wait_until="domcontentloaded")
        page.wait_for_timeout(500)
        assert page.locator("text=Evolve").count() == 0
        assert page.locator("text=ClawSocket").count() == 0
