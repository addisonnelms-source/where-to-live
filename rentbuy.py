"""The rent vs. buy model. Pure functions (no Streamlit) so the arithmetic can be tested on its own.

Everything is in nominal dollars. All percentages are annual unless the name says otherwise.
The method is written out for visitors on the "How this works" page; keep the two in step.
"""
from dataclasses import dataclass

MAX_YEARS = 30


@dataclass
class Assumptions:
    down_pct: float = 20.0         # down payment, % of price
    rate: float = 7.0              # mortgage interest rate, % per year
    term: int = 30                 # loan term, years
    tax_pct: float = 1.0           # property tax, % of home value per year
    ins_pct: float = 0.5           # homeowners insurance, % of home value per year
    maint_pct: float = 1.0         # maintenance and repairs, % of home value per year
    close_pct: float = 3.0         # buying costs, % of price (paid at purchase)
    sell_pct: float = 6.0          # selling costs, % of sale price (paid at sale)
    appr_pct: float = 3.0          # home price growth, % per year
    rent_growth_pct: float = 3.0   # rent growth, % per year
    invest_pct: float = 4.0        # return the cash put into a home could earn if invested, % per year
    years: int = 7                 # how long the visitor plans to stay


def monthly_payment(principal, rate_pct, term_years):
    """Level monthly mortgage payment (principal and interest)."""
    r, n = rate_pct / 100 / 12, term_years * 12
    return principal / n if r == 0 else principal * r / (1 - (1 + r) ** -n)


def balance_after(principal, rate_pct, term_years, months_paid):
    """Loan balance left after a number of monthly payments."""
    r, n = rate_pct / 100 / 12, term_years * 12
    k = min(months_paid, n)
    if r == 0:
        return principal * (1 - k / n)
    pay = monthly_payment(principal, rate_pct, term_years)
    return principal * (1 + r) ** k - pay * ((1 + r) ** k - 1) / r


def net_cost_buy(price, a: Assumptions, years):
    """Money the buyer is out of pocket after `years`, after selling the home.

    = down payment + buying costs + every mortgage payment + property tax + insurance + maintenance
      - what the sale brings in after repaying the loan and paying selling costs
      + what the down payment and buying costs could have earned if invested instead.
    """
    down, close = price * a.down_pct / 100, price * a.close_pct / 100
    loan = price - down
    pay = monthly_payment(loan, a.rate, a.term)
    months = int(years * 12)
    payments = pay * min(months, a.term * 12)
    running = sum(price * (1 + a.appr_pct / 100) ** y * (a.tax_pct + a.ins_pct + a.maint_pct) / 100 for y in range(int(years)))
    sale_price = price * (1 + a.appr_pct / 100) ** years
    proceeds = sale_price - balance_after(loan, a.rate, a.term, months) - sale_price * a.sell_pct / 100
    opportunity = (down + close) * ((1 + a.invest_pct / 100) ** years - 1)
    return down + close + payments + running - proceeds + opportunity


def net_cost_rent(rent, a: Assumptions, years):
    """Total rent paid over `years`, with the rent rising each year."""
    return sum(12 * rent * (1 + a.rent_growth_pct / 100) ** y for y in range(int(years)))


def monthly_costs(price, rent, a: Assumptions):
    """Year-one monthly cost of owning (by part) and of renting."""
    loan = price * (1 - a.down_pct / 100)
    parts = {
        "Mortgage (principal + interest)": monthly_payment(loan, a.rate, a.term),
        "Property tax": price * a.tax_pct / 100 / 12,
        "Home insurance": price * a.ins_pct / 100 / 12,
        "Maintenance and repairs": price * a.maint_pct / 100 / 12,
    }
    return parts, sum(parts.values()), rent


def analyze(price, rent, a: Assumptions):
    """Everything the page shows for one county."""
    parts, owner, rent_m = monthly_costs(price, rent, a)
    ys = list(range(0, MAX_YEARS + 1))
    buy = [0.0] + [net_cost_buy(price, a, y) for y in ys[1:]]
    rnt = [0.0] + [net_cost_rent(rent, a, y) for y in ys[1:]]
    breakeven = next((y for y in ys[1:] if buy[y] <= rnt[y]), None)  # first year buying is no costlier than renting
    h = int(a.years)
    return dict(parts=parts, owner_monthly=owner, rent_monthly=rent_m, price_to_rent=price / (12 * rent),
                years=ys, buy=buy, rent=rnt, breakeven=breakeven, horizon_buy=buy[h], horizon_rent=rnt[h],
                horizon_gap=rnt[h] - buy[h])  # positive: buying costs less over the horizon
