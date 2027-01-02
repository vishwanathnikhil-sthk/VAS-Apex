"""All the pages of the modules, and what each status means (Help)."""
from . import bill, buy, expense, pages_money, pages_over, pages_pcs, pages_presale, pages_ready, pages_site, pages_stock, pages_subcon, pages_tax, pages_team, pages_trade, pages_work, plan, presale, recover, rfq, sales, stores, work

MEANINGS = sum((m.MEANINGS for m in (sales, presale, rfq, stores, plan, buy, recover, bill, expense, work)), [])


def add(app):
    for part in (pages_work, pages_team, pages_money, pages_pcs, pages_tax, pages_subcon, pages_trade, pages_presale, pages_stock, pages_site, pages_ready, pages_over):
        part.add(app)
    app.jinja_env.globals["meanings"] = {(k, s): m for k, s, m in MEANINGS}
