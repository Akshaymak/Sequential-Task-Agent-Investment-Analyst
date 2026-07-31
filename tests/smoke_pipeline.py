"""Quick end-to-end smoke test – not part of the pytest suite."""
import asyncio
import json
import sys


async def smoke(ticker: str) -> None:
    from backend.pipeline import run_pipeline

    result = await run_pipeline(ticker)
    hist   = result.get("yfinance", {}).get("history", [])
    kpis   = result.get("kpis", {})
    ratios = result.get("ratios", {})
    comp   = result.get("competitor_analysis", {})
    sent   = result.get("sentiment_analysis", {}).get("aggregate", {})
    rec    = result.get("recommendation", {})
    resolved = result.get("ticker", ticker)

    print(f"--- {ticker} (resolved: {resolved}) ---")
    print(f"  history rows  : {len(hist)}")
    first_date = hist[0]["Date"] if hist else "NONE"
    print(f"  first date    : {first_date}")
    print(f"  revenue       : {kpis.get('revenue')}")
    print(f"  gross_margin  : {ratios.get('gross_margin')}")
    print(f"  net_margin    : {ratios.get('net_margin')}")
    print(f"  roe           : {ratios.get('roe')}")
    print(f"  peers         : {comp.get('peers', [])}")
    print(f"  comp rows     : {len(comp.get('comparison_table', []))}")
    print(f"  sentiment     : {sent.get('overall_sentiment')} "
          f"(pos={sent.get('positive_count')} neg={sent.get('negative_count')})")
    print(f"  recommendation: {rec.get('recommendation')}")

    try:
        json.dumps(result)
        print("  JSON serialise: OK")
    except Exception as exc:
        print(f"  JSON serialise: FAIL – {exc}")
        sys.exit(1)


if __name__ == "__main__":
    tickers = sys.argv[1:] or ["AAPL", "RELIANCE"]
    for t in tickers:
        asyncio.run(smoke(t))
        print()
