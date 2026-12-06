import argparse
import csv
import sqlite3
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path
import random


def load_client_values(path):
    values = {}
    with open(path, newline='', encoding='utf-8-sig') as source:
        for row in csv.DictReader(source):
            client_id = row['client_id'].strip()
            value = Decimal(row['total_portfolio_value'])
            if not client_id or client_id in values or not value.is_finite() or value < 0:
                raise ValueError(f'Invalid or duplicate client value: {client_id!r}')
            values[client_id] = value
    return values


def parse_optional_decimal(value):
    if not value:
        return None
    try:
        number = Decimal(value)
        return str(number) if number.is_finite() else None
    except InvalidOperation:
        return None


def create_database(csv_path, database_path, client_values=None):
    with open(csv_path, newline='', encoding='utf-8-sig') as source:
        rows = list(csv.DictReader(source))

    if client_values is not None:
        market_values = [None] * len(rows)
        weight_totals = {}
        try:
            for index, row in enumerate(rows):
                client_id = row['Client']
                if client_id not in client_values:
                    raise ValueError(f'Missing portfolio value for {client_id}')
                weight = Decimal(row['Portfolio Weight'])
                value = client_values[client_id]
                if not weight.is_finite() or weight < 0 or weight > 1:
                    raise ValueError(f'Invalid portfolio weight for {client_id}: {weight}')
                if not value.is_finite() or value < 0:
                    raise ValueError(f'Invalid portfolio value for {client_id}: {value}')
                weight_totals[client_id] = weight_totals.get(client_id, Decimal(0)) + weight
                market_values[index] = str(weight * value)
        except InvalidOperation as error:
            raise ValueError('Invalid portfolio weight or value') from error
        for client_id, total in weight_totals.items():
            if total != Decimal(1):
                raise ValueError(f'Portfolio weights for {client_id} total {total}, not 1')
    else:
        market_values = [Decimal(random.randint(1000, 100000)) for _ in rows]

    with open(database_path, 'xb'):
        pass

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute('CREATE TABLE clients (client_id TEXT, client_name TEXT)')
        connection.execute(
            'CREATE TABLE accounts (account_id TEXT, client_id TEXT, account_number TEXT)'
        )
        connection.execute(
            'CREATE TABLE holdings (holding_id TEXT, account_id TEXT, client_id TEXT, '
            'cusip TEXT, ticker TEXT, holdings_marketvalue DECIMAL)'
        )
        connection.execute(
            'CREATE TABLE security_master ('
            'cusip TEXT, ticker TEXT, security_name TEXT, '
            'asset_class TEXT, asset_subclass TEXT, asset_type TEXT, asset_subtype TEXT, '
            'market_cap DECIMAL, price DECIMAL, valuation_date TEXT, price_basis TEXT, '
            'coupon_or_discount DECIMAL, issue_date TEXT, maturity_date TEXT, '
            'valuation_source TEXT'
            ')'
        )

        clients = set()
        accounts = set()
        securities = set()
        for index, row in enumerate(rows, start=1):
            client_id = row['Client']
            account_id = row['Account']
            cusip = row['CUSIP'] or None
            ticker = row['Ticker'] or None

            if client_id not in clients:
                connection.execute('INSERT INTO clients VALUES (?, ?)', (client_id, None))
                clients.add(client_id)
            if (account_id, client_id) not in accounts:
                connection.execute(
                    'INSERT INTO accounts VALUES (?, ?, ?)', (account_id, client_id, None)
                )
                accounts.add((account_id, client_id))
            connection.execute(
                'INSERT INTO holdings VALUES (?, ?, ?, ?, ?, ?)',
                (str(index), account_id, client_id, cusip, ticker,
                 str(market_values[index - 1])),
            )

            security_key = ('cusip', cusip) if cusip else ('ticker', ticker)
            if security_key not in securities:
                connection.execute(
                    'INSERT INTO security_master VALUES ('
                    '?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?'
                    ')',
                    (
                        cusip, ticker, row['Security Description'] or None,
                        row['Asset Class'] or None, row['Asset Allocation'] or None,
                        row.get('Allocation Level') or None, None,
                        parse_optional_decimal(row.get('Market Cap USD')),
                        parse_optional_decimal(row.get('Price USD / Auction Price per $100')),
                        row.get('Valuation Date') or None,
                        row.get('Price Basis') or None,
                        parse_optional_decimal(row.get('Coupon / Discount Rate (%)')),
                        row.get('Issue Date') or None,
                        row.get('Maturity Date') or None,
                        row.get('Valuation Source') or None,
                    ),
                )
                securities.add(security_key)


def main():
    parser = argparse.ArgumentParser(description='Create a SQLite database from a client portfolio CSV.')
    parser.add_argument(
        '--csv', type=Path, default=Path(__file__).with_name('sample_client_portfolio.csv')
    )
    parser.add_argument(
        '--database', type=Path, default=Path(__file__).with_name('client_portfolio.sqlite')
    )
    parser.add_argument(
        '--client-values', type=Path,
        help='CSV with client_id and total_portfolio_value columns',
    )
    args = parser.parse_args()
    values = load_client_values(args.client_values) if args.client_values else None
    create_database(args.csv, args.database, values)
    print(f'Created {args.database}')


if __name__ == '__main__':
    main()