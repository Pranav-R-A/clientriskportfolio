equity = {
        'US All Cap': 3,
        'US Large Cap': 3,
        'US Mid Cap': 3.25,
        'US Small Cap': 3.50,
        'Developed International Equities Large and Mid Cap': 3.25,
        'Developed International Equities Small Cap': 3.50,
        'Emerging Market Equities Large and Mid Cap': 3.50,
        'Emerging Market Equities Small Cap': 3.75,
        'Global Equities Large and Mid Cap': 3.00,
        'Global Equities Small Cap': 3.50,
        'REITs': 3.25,
        'Infrastructure': 3.25,
        'Options': 3.75,
        'Other Equity Derivatives': 3.75
    }

fixed_income = {
        'Ultra-short Fixed Income': 2.00,
        'Tax-Exempt Investment Grade - Short Term': 2,
        'Tax-Exempt Investment Grade - Intermediate Term': 2.25,
        'Tax-Exempt Investment Grade - Long Term': 2.50,
        'US Taxable Investment Grade - Short Term': 2,
        'US Taxable Investment Grade - Intermediate Term': 2.25,
        'US Taxable Investment Grade - Long Term': 2.50,
        'Tax Exempt High Yield': 3.00,
        'US Taxable High Yield Corporate': 3.00,
        'Floating Rate Bank Loans': 3.00,
        'US Preferreds': 3.00,
        'US Convertibles': 3.00,
        'US TIPS': 2,
        'Developed International Fixed Income': 2.5,
        'Emerging Market Sovereign Debt - Hard Currency': 3.25,
        'Emerging Market Sovereign Debt - Local Currency': 3.50,
        'Loans': 0,
        'Promissory Notes and Receivables': 1,
        'Other Fixed Income Derivatives': 0
    }


factor_adjustment_weights = {
    'Common Equity': {
        'Beta (3Y Adjusted)': 0.4,
        'Credit Rating (S&P)': 0.3,
        'ADTV (Shares, 30-Day Average)': 0.2,
        'Marked Cap (USD Billions)': 0.1
    },
    'Fixed Income Securities': {
        'Effective Duration (Years)': 0.5,
        'Credit Rating (S&P)': 0.35,
        'Liquidity - Amount Outstanding/Issue Amount': 0.15
    }
}
        
# Common Equity Factors:
# Beta (3Y Adjusted): <0.8: 0, 0.8-1.2: 0, 1.2-1.5: 0.5, 1.5-1.8: 0.75, > 1.8: 1
# Credit Rating (S&P): AAA: 0, AA: 0, A: 0, BBB: 0.25, BB: 0.75, B: 1.25, CCC: 1.5, D: 1.5, NR: 0.5
# ADTV (Shares, 30-Day Average): >1M: 0, 250K-1M: 0.25, 50K-250K: 0.5, 10K-50K: 0.75, <10K: 1
# Market Cap (USD Billions): >10: 0, 2-10: 0, 0.25 - 2: 0.25, <0.25: 0.5

# Fixed Income Securities Factors:
# Effective Duration (Years): <1: 0, 1-3: 0, 3-7: 0.5, 7-12: 1, >12: 1.5
# Credit Rating (S&P): AAA: 0, AA: 0, A: 0, BBB: 0.25, BB: 0.75, B: 1.25, CCC: 1.5, D: 1.5, NR: 0.5
# Liquidity - Amount Outstanding/Issue Amount: >500M: 0, 250M-500M: 0.25, 100M-250M: 0.5, 50M-100M: 0.75, <50M: 1

def calculate_adjusted_rating(holding):
    from decimal import Decimal, ROUND_HALF_UP

    allocation_ratings = equity if holding['asset_class'] == 'Common Equity' else fixed_income
    default_rating = allocation_ratings[holding['asset_allocation']]
    weights = factor_adjustment_weights[holding['asset_class']]
    factor_adjustment = sum(
        holding['factor_scores'][factor] * weight
        for factor, weight in weights.items()
    )
    adjusted_rating = Decimal(str(default_rating)) + Decimal(str(factor_adjustment))
    return float(adjusted_rating.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))

def market_cap_factor(market_cap):
    if market_cap is None:
        return 0
    market_cap_billions = float(market_cap) / 1_000_000_000
    if market_cap_billions >= 10:
        return 0
    if market_cap_billions >= 2:
        return 0
    if market_cap_billions >= 0.25:
        return 0.25
    return 0.5


def effective_duration_factor(issue_date, maturity_date, valuation_date=None):
    from datetime import date

    if not maturity_date:
        return 0
    try:
        end = date.fromisoformat(maturity_date)
        start = date.today() if valuation_date is None else date.fromisoformat(valuation_date)
        years = max((end - start).days / 365.25, 0)
    except (TypeError, ValueError):
        return 0

    if years < 1:
        return 0
    if years < 3:
        return 0
    if years < 7:
        return 0.5
    if years < 12:
        return 1
    return 1.5


def load_client_portfolio(database_path):
    import sqlite3

    portfolio = []
    with sqlite3.connect(database_path) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT h.client_id, h.account_id, h.cusip, h.ticker,
                   h.holdings_marketvalue,
                   s.asset_class, s.asset_subclass, s.market_cap,
                   s.coupon_or_discount, s.issue_date, s.maturity_date
            FROM holdings h
            LEFT JOIN security_master s
              ON (h.cusip IS NOT NULL AND h.cusip = s.cusip)
              OR (h.cusip IS NULL AND h.ticker = s.ticker)
            """
        ).fetchall()

    for row in rows:
        asset_class = row['asset_class']
        if asset_class == 'Common Equity':
            factor_scores = {
                'Beta (3Y Adjusted)': 0,
                'Credit Rating (S&P)': 0,
                'ADTV (Shares, 30-Day Average)': 0,
                'Marked Cap (USD Billions)': market_cap_factor(row['market_cap']),
            }
            rating_asset_class = 'Common Equity'
        elif asset_class in ('Fixed Income', 'Fixed Income Securities'):
            factor_scores = {
                'Effective Duration (Years)': effective_duration_factor(
                    row['issue_date'], row['maturity_date']
                ),
                'Credit Rating (S&P)': 0,
                'Liquidity - Amount Outstanding/Issue Amount': 0,
            }
            rating_asset_class = 'Fixed Income Securities'
        else:
            continue

        portfolio.append({
            'client_id': row['client_id'],
            'account_id': row['account_id'],
            'ticker': row['ticker'],
            'cusip': row['cusip'],
            'asset_class': rating_asset_class,
            'asset_allocation': row['asset_subclass'],
            'portfolio_weight': float(row['holdings_marketvalue'] or 0),
            'factor_scores': factor_scores,
        })
    return portfolio

def calculate_weighted_average_rating(holdings):
    total_weight = sum(holding['portfolio_weight'] for holding in holdings)
    if total_weight == 0:
        return None

    weighted_rating = sum(
        calculate_adjusted_rating(holding) * holding['portfolio_weight']
        for holding in holdings
    )
    return round(weighted_rating / total_weight, 2)


def main():
    from pathlib import Path

    database_path = Path(__file__).with_name('client_portfolio.sqlite')
    client_portfolio = load_client_portfolio(database_path)

    accounts = {}
    clients = {}
    for holding in client_portfolio:
        client_id = holding['client_id']
        account_id = holding['account_id']

        accounts.setdefault(account_id, []).append(holding)
        clients.setdefault(client_id, []).append(holding)

    print("Per-Account Weighted Average Rating:")
    for account_id, holdings in sorted(accounts.items()):
        rating = calculate_weighted_average_rating(holdings)
        print(f"  {account_id}: {rating if rating is not None else 'N/A'}")

    print("\nPer-Client Weighted Average Rating:")
    for client_id, holdings in sorted(clients.items()):
        rating = calculate_weighted_average_rating(holdings)
        print(f"  {client_id}: {rating if rating is not None else 'N/A'}")


if __name__ == "__main__":
    main()

# Schema:
# Client Portfolio SQLite Schema:
# CREATE TABLE clients (
#     client_id TEXT,
#     client_name TEXT
# );

# CREATE TABLE accounts (
#     account_id TEXT,
#     client_id TEXT,
#     account_number TEXT
# );

# CREATE TABLE holdings (
#     holding_id TEXT,
#     account_id TEXT,
#     client_id TEXT,
#     cusip TEXT,
#     holdings_marketvalue DECIMAL
# );

# CREATE TABLE security_master (
#     cusip TEXT,
#     ticker TEXT,
#     security_name TEXT,
#     asset_class TEXT,
#     asset_subclass TEXT,
#     asset_type TEXT,
#     asset_subtype TEXT
# );