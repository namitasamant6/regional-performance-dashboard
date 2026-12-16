"""
Generates the fictional sample data for the Regional Performance Dashboard.
Company, stores, people, products and numbers are all invented.
Deterministic: the same seed always produces the same files.
Usage:  python tools/generate_data.py  [output_folder]   (default: ./data)
"""
import sys, os, math, datetime as dt
import numpy as np, pandas as pd

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "data")
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(20261216)

START, ASAT, END = dt.date(2024, 7, 1), dt.date(2026, 12, 15), dt.date(2027, 6, 30)

# ---------------------------------------------------------------- Date
def fy_start(d):
    """Retail fiscal year starts on the Monday on or before 1 July."""
    y = d.year if d >= dt.date(d.year, 7, 1) - dt.timedelta(days=dt.date(d.year, 7, 1).weekday()) else d.year - 1
    j = dt.date(y, 7, 1)
    return y, j - dt.timedelta(days=j.weekday())

dates = [START + dt.timedelta(days=i) for i in range((END - START).days + 1)]
asat_fy, asat_fys = fy_start(ASAT)
asat_wk = (ASAT - asat_fys).days // 7
rows = []
for d in dates:
    y, s = fy_start(d)
    wk = (d - s).days // 7 + 1
    fy_cap = f"{y}/{str(y + 1)[2:]}"
    rows.append(dict(
        DateKey=d.isoformat(),
        FiscalYearCaption=fy_cap, FiscalYearNumber=y + 1,
        FiscalMonthCaption=f"{str(d.year)[2:]}-{d.strftime('%b')}", FiscalMonthKey=d.year * 100 + d.month,
        FiscalWeekOfYear=wk, FiscalWeekOfYearCaption=f"Wk {wk:02d}",
        FiscalWeekCaption=f"Wk {wk} {fy_cap}", FiscalWeekKey=(y + 1) * 100 + wk,
        FiscalDayCaption=d.strftime("%a %d/%m/%y"),
        DayOfWeek=d.strftime("%a"), DayOfWeekNumber=d.weekday() + 1,
        RelativeDate=(d - ASAT).days,
        RelativeFiscalYear=y - asat_fy,
        RelativeFiscalMonth=(d.year * 12 + d.month) - (ASAT.year * 12 + ASAT.month),
        RelativeFiscalWeek=((d - asat_fys).days // 7) - asat_wk,
    ))
date_df = pd.DataFrame(rows)
# relative fiscal week across years: count Mondays between week starts
wk_start = pd.to_datetime(date_df.DateKey) - pd.to_timedelta(pd.to_datetime(date_df.DateKey).dt.weekday, unit="D")
asat_ws = pd.Timestamp(ASAT - dt.timedelta(days=ASAT.weekday()))
date_df["RelativeFiscalWeek"] = ((wk_start - asat_ws).dt.days // 7).astype(int)
date_df.to_csv(f"{OUT}/Date.csv", index=False)

# ---------------------------------------------------------------- Hour
hour_df = pd.DataFrame({"HourKey": range(24),
                        "OrderHour": [f"{(h % 12) or 12} {'AM' if h < 12 else 'PM'}" for h in range(24)]})
hour_df.to_csv(f"{OUT}/Hour.csv", index=False)

# ---------------------------------------------------------------- Store
regions = {  # region -> (states, supply DC)
    "NORTH REGION": (["QLD", "NT"], "DC North"),
    "NORTH EAST REGION": (["QLD", "NSW"], "DC North"),
    "EAST REGION": (["NSW", "ACT"], "DC East"),
    "SOUTH REGION": (["VIC", "TAS"], "DC South"),
    "WEST REGION": (["WA", "SA"], "DC West"),
}
names = ["Lakeview", "Hillcrest", "Riverbend", "Oakridge", "Maple Park", "Cedar Grove", "Harbourside", "Bayview",
         "Kingsford Plaza", "Summit Hill", "Willow Creek", "Ironbark", "Silverwater Park", "Greenfields", "Northgate",
         "Southpoint", "Eastlake", "Westbrook", "Pinewood", "Coral Bay", "Redgum Valley", "Stonebridge", "Fairhaven",
         "Ashwood", "Banksia Heights", "Copperleaf", "Driftwood", "Elmstead", "Foxhill", "Glenmore", "Highgate", "Juniper"]
store_rows, k = [], 1
per_region = [7, 5, 7, 7, 4]
for (reg, (states, dc)), n in zip(regions.items(), per_region):
    for i in range(n):
        st = states[i % len(states)]
        store_rows.append(dict(StoreKey=k, StoreName=f"NW {names[k - 1]}", Region=reg, State=st,
                               StateLabel={"QLD": "Queensland", "NT": "Northern Territory", "NSW": "New South Wales",
                                           "ACT": "Australian Capital Territory", "VIC": "Victoria", "TAS": "Tasmania",
                                           "WA": "Western Australia", "SA": "South Australia"}[st],
                               StoreType="Metro" if rng.random() < 0.65 else "Regional",
                               StoreTier=rng.choice(["A", "B", "C"], p=[0.3, 0.45, 0.25]),
                               SupplyDC=dc, ShowroomSQM=int(rng.integers(16, 46)) * 100, StoreStatus="Open"))
        k += 1
# two closed stores (closed mid FY26) sit in the 'zClosed Stores' group, like the original model
for i in range(2):
    store_rows.append(dict(StoreKey=k, StoreName=f"NW {names[k - 1]}", Region="zClosed Stores", State="VIC" if i else "NSW",
                           StateLabel="Victoria" if i else "New South Wales", StoreType="Metro", StoreTier="C",
                           SupplyDC="DC South" if i else "DC East", ShowroomSQM=1800, StoreStatus="Closed"))
    k += 1
store_df = pd.DataFrame(store_rows)
store_df["Strength"] = np.round(rng.uniform(0.7, 1.35, len(store_df)) * store_df.StoreTier.map({"A": 1.25, "B": 1.0, "C": 0.8}), 3)
store_df.drop(columns="Strength").to_csv(f"{OUT}/Store.csv", index=False)
open_until = {r.StoreKey: (dt.date(2025, 11, 30) if r.StoreStatus == "Closed" else END) for r in store_df.itertuples()}

# ---------------------------------------------------------------- Product
cats = {  # category: [(sub category, code, price range, cost ratio, weight)]
    "LOUNGES": [("Sofas", "LSF", (899, 3499), .46, 6), ("Modulars", "LMD", (1999, 5499), .45, 3), ("Recliners", "LRC", (699, 2999), .48, 3), ("Sofa Beds", "LSB", (899, 2299), .5, 2)],
    "BEDROOM": [("Bed Frames", "BBF", (399, 1899), .47, 4), ("Bedside Tables", "BBT", (149, 599), .45, 3), ("Tallboys", "BTB", (299, 999), .46, 2)],
    "MATTRESSES": [("Mattresses", "MMT", (499, 3299), .42, 5), ("Bases", "MBS", (299, 999), .5, 2)],
    "DINING": [("Dining Tables", "DTB", (499, 2499), .47, 3), ("Dining Chairs", "DCH", (99, 449), .49, 4), ("Bar Stools", "DBS", (99, 299), .5, 2)],
    "LIVING": [("Coffee Tables", "VCT", (199, 999), .46, 3), ("Entertainment Units", "VEU", (299, 1599), .47, 3), ("Bookcases", "VBC", (149, 699), .48, 2)],
    "OUTDOOR": [("Outdoor Lounges", "OLG", (699, 2999), .5, 2), ("Outdoor Dining", "ODN", (599, 2499), .5, 2)],
    "ACCESSORIES": [("Cushions & Throws", "ACT", (29, 149), .4, 4), ("Rugs", "ARG", (149, 899), .42, 3), ("Lighting", "ALT", (79, 399), .44, 2)],
    "DELIVERY": [("Home Delivery", "SDL", (79, 249), .8, 0)],
}
materials = {"LOUNGES": ["Fabric", "Leather", "Velvet", "Boucle"], "BEDROOM": ["Oak Veneer", "Pine", "Upholstered"],
             "MATTRESSES": ["Pocket Spring", "Latex", "Memory Foam"], "DINING": ["Oak", "Walnut", "Metal", "Marble Look"],
             "LIVING": ["Oak", "Walnut", "Gloss White"], "OUTDOOR": ["Aluminium", "Teak", "Wicker"],
             "ACCESSORIES": ["Cotton", "Wool", "Linen"], "DELIVERY": ["Service"]}
colours = ["Charcoal", "Stone", "Ivory", "Navy", "Sage", "Natural", "Black", "Walnut", "Sand", "Slate"]
adj = ["Aria", "Bondi", "Carter", "Dalton", "Ellis", "Fraser", "Harper", "Isla", "Jasper", "Kona", "Linden", "Mason",
       "Nova", "Orion", "Parker", "Quinn", "Rowan", "Sienna", "Tate", "Vale", "Winston", "Zara", "Ashby", "Brooke", "Cove"]
prod_rows, pk = [], 1
for cat, subs in cats.items():
    for sub, code, (lo, hi), cr, w in subs:
        n = 1 if cat == "DELIVERY" else 5 + w
        for i in range(n):
            nm = "Standard Home Delivery" if cat == "DELIVERY" else f"{adj[(pk * 7) % len(adj)]} {sub[:-1] if sub.endswith('s') else sub}"
            price = round(float(rng.uniform(lo, hi)) / 10) * 10 - 1
            prod_rows.append(dict(ProductKey=pk, ProductCode=f"{code}{1000 + pk}", ProductName=f"{nm} {i + 1:02d}" if cat != "DELIVERY" else nm,
                                  Category=cat, SubCategory=sub, SubCategoryCode=code,
                                  Material=str(rng.choice(materials[cat])), Colour=str(rng.choice(colours)) if cat != "DELIVERY" else "N/A",
                                  ProductStatus=str(rng.choice(["Active", "Active", "Active", "Clearance", "Discontinued"])),
                                  RetailPrice=price, CostRatio=round(cr + rng.normal(0, .03), 3),
                                  SupplierCode=f"SUP{100 + (pk * 13) % 37:03d}", SupplierName=f"Supplier {chr(65 + (pk * 13) % 26)}{(pk * 7) % 9 + 1}",
                                  SupplierProductCode=f"V-{rng.integers(10000, 99999)}",
                                  IsDropShipItem="Yes" if (cat in ("OUTDOOR", "ACCESSORIES") and rng.random() < .35) else "No",
                                  Weight=w))
            pk += 1
prod_df = pd.DataFrame(prod_rows)
prod_df.drop(columns=["CostRatio", "Weight"]).to_csv(f"{OUT}/Product.csv", index=False)

# ---------------------------------------------------------------- Channel (bridge) and Discount Reason
chan_df = pd.DataFrame([dict(ChannelKey=1, ChannelName="Stores", DropshipFlag="No"),
                        dict(ChannelKey=2, ChannelName="Stores", DropshipFlag="Yes"),
                        dict(ChannelKey=3, ChannelName="Online", DropshipFlag="No"),
                        dict(ChannelKey=4, ChannelName="Online", DropshipFlag="Yes")])
chan_df.to_csv(f"{OUT}/Channel.csv", index=False)
reasons = ["No Discount", "Price Match", "Manager Discretion", "Bundle Deal", "Staff Discount", "Floor Stock Sale",
           "Minor Damage", "Loyalty Offer", "SO Markdown"]
reason_df = pd.DataFrame({"DiscountReasonKey": range(len(reasons)), "DiscountReason": reasons})
reason_df.to_csv(f"{OUT}/DiscountReason.csv", index=False)

# ---------------------------------------------------------------- Traffic (store x day x trading hour)
first = ["Alex", "Sam", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Avery", "Quinn", "Drew", "Harper",
         "Reese", "Rowan", "Skyler", "Emerson", "Logan", "Peyton", "Hayden", "Kai", "Mia", "Leo", "Noah", "Ava", "Liam",
         "Zoe", "Ethan", "Ruby", "Oscar", "Chloe", "Lucas", "Grace", "Hugo", "Ivy", "Max", "Ella"]
last = ["Smith", "Nguyen", "Brown", "Wilson", "Taylor", "Chen", "Patel", "Martin", "Kelly", "Walker", "Young", "King",
        "Wright", "Scott", "Green", "Baker", "Adams", "Nelson", "Hill", "Campbell", "Mitchell", "Roberts", "Carter",
        "Phillips", "Evans", "Turner", "Torres", "Parker", "Collins", "Edwards", "Stewart", "Morris", "Murphy", "Cook"]
staff = {s: [f"{first[(s * 5 + i * 3) % len(first)]} {last[(s * 7 + i * 11) % len(last)]}" for i in range(int(rng.integers(4, 7)))]
         for s in store_df.StoreKey}

hours_profile = {9: .05, 10: .09, 11: .12, 12: .13, 13: .13, 14: .13, 15: .12, 16: .11, 17: .07, 18: .03, 19: .02}
d_arr = pd.to_datetime([d for d in dates if d <= ASAT])
dow_factor = np.array([.75, .8, .85, 1.0, .95, 1.45, 1.4])  # Mon..Sun
def season(d):  # EOFY (June) + Boxing Day/Jan + Black Friday lifts
    m, day = d.month, d.day
    f = {1: 1.15, 2: .85, 3: .95, 4: 1.0, 5: 1.05, 6: 1.3, 7: 1.05, 8: .9, 9: .92, 10: .98, 11: 1.12, 12: 1.08}[m]
    if m == 12 and day >= 26: f *= 1.5
    if m == 11 and 24 <= day <= 30: f *= 1.35
    return f
seas = np.array([season(d) for d in d_arr])
growth = np.array([1.0 + 0.07 * ((d - pd.Timestamp(START)).days / 365) for d in d_arr])  # ~7% p.a.

traffic_rows = []
for s in store_df.itertuples():
    base = 21 * s.Strength
    for i, d in enumerate(d_arr):
        if d.date() > open_until[s.StoreKey]: break
        dow = d.weekday()
        if d.month == 12 and d.day == 25: continue
        daily = base * dow_factor[dow] * seas[i] * growth[i] * rng.lognormal(0, .12)
        last_hr = 20 if dow == 3 else 17  # late-night trading Thursday
        for h, p in hours_profile.items():
            if h > last_hr: continue
            p2 = p * (1.6 if (dow == 3 and h >= 18) else 1)
            traffic_rows.append((d.date().isoformat(), s.StoreKey, h, int(rng.poisson(max(daily * p2, .1)))))
traffic_df = pd.DataFrame(traffic_rows, columns=["DateKey", "StoreKey", "HourKey", "Traffic"])
traffic_df = traffic_df[traffic_df.Traffic > 0]
traffic_df.to_csv(f"{OUT}/Traffic.csv", index=False)

# ---------------------------------------------------------------- Sales (order line grain)
sellable = prod_df[prod_df.Category != "DELIVERY"].reset_index(drop=True)
pw = sellable.Weight.to_numpy(float); pw /= pw.sum()
delivery = prod_df[prod_df.Category == "DELIVERY"].iloc[0]
cost_ratio = dict(zip(prod_df.ProductKey, prod_df.CostRatio))
notes_pool = ["", "", "", "", "Customer to confirm colour", "Deliver after 2pm", "Price matched competitor quote",
              "Floor stock - sold as is", "Bundle with matching chairs", "Upstairs delivery", "Gift - no invoice in box"]
tr = traffic_df.groupby(["DateKey", "StoreKey", "HourKey"]).Traffic.sum()
lines, order_no = [], 5000000
for (dkey, skey, h), t in tr.items():
    n_orders = rng.binomial(t, 0.115)
    for _ in range(n_orders):
        order_no += 1
        chan_online = False
        # lines on this order
        nl = 1 + rng.poisson(0.45)
        prods = sellable.iloc[rng.choice(len(sellable), nl, p=pw)]
        cust = f"{first[rng.integers(len(first))]} {last[rng.integers(len(last))]}"
        sp = staff[skey][rng.integers(len(staff[skey]))]
        reason = int(rng.choice(len(reasons), p=[.62, .08, .07, .06, .03, .05, .03, .03, .03]))
        disc_pct = 0 if reason == 0 else float(rng.choice([.05, .1, .15, .2, .25, .3], p=[.2, .3, .2, .15, .1, .05]))
        od = dt.date.fromisoformat(dkey)
        for ln, p in enumerate(prods.itertuples(), 1):
            qty = 1 if p.Category in ("LOUNGES", "MATTRESSES", "BEDROOM", "OUTDOOR") or rng.random() < .6 else int(rng.integers(2, 7))
            gross = p.RetailPrice * qty
            disc = round(gross * disc_pct, 2)
            made_to_order = p.Category in ("LOUNGES", "OUTDOOR") and rng.random() < .5
            lead = int(rng.integers(42, 85)) if made_to_order else int(rng.integers(2, 16))
            dd = od + dt.timedelta(days=lead)
            cost = round(gross * cost_ratio[p.ProductKey], 2)
            lines.append((order_no, ln, dkey, h, dd.isoformat() if dd <= ASAT else "", skey,
                          int(p.ProductKey), 2 if p.IsDropShipItem == "Yes" else 1, cust, sp, reason if disc > 0 else 0,
                          notes_pool[rng.integers(len(notes_pool))], qty, p.RetailPrice, disc, round(gross - disc, 2), cost,
                          round(cost * 1.06, 2), round(gross * .045, 2)))
        if rng.random() < .30:  # paid home delivery line
            dd = od + dt.timedelta(days=int(rng.integers(3, 20)))
            price = float(delivery.RetailPrice)
            lines.append((order_no, len(prods) + 1, dkey, h, dd.isoformat() if dd <= ASAT else "", skey, int(delivery.ProductKey), 1,
                          cust, sp, 0, "", 1, price, 0.0, price, round(price * .8, 2), round(price * .8, 2), 0.0))
cols = ["OrderNumber", "OrderLine", "OrderDate", "HourKey", "DeliveredDate", "StoreKey", "ProductKey", "ChannelKey",
        "CustomerName", "SalesPersonName", "DiscountReasonKey", "LineNotes", "Qty", "RetailPrice", "DiscountAmount",
        "LineAmount", "COGS", "PurchasePrice", "DeliveryCost"]
sales = pd.DataFrame(lines, columns=cols)

# online orders (no traffic) attributed to the nearest store, any hour 6am-11pm
n_online = int(sales.OrderNumber.nunique() * 0.13)
open_stores = store_df[store_df.StoreStatus == "Open"].StoreKey.to_numpy()
online = []
day_list = [d.date() for d in d_arr]
day_w = seas * growth; day_w /= day_w.sum()
for _ in range(n_online):
    order_no += 1
    od = day_list[rng.choice(len(day_list), p=day_w)]
    h = int(rng.choice(range(6, 24), p=np.array([1, 2, 3, 4, 5, 6, 6, 6, 6, 6, 6, 7, 8, 9, 10, 9, 6, 3], float) / 103))
    skey = int(rng.choice(open_stores))
    p = sellable.iloc[rng.choice(len(sellable), p=pw)]
    qty = 1
    gross = p.RetailPrice
    disc = round(gross * (.1 if rng.random() < .2 else 0), 2)
    dd = od + dt.timedelta(days=int(rng.integers(3, 30)))
    cost = round(gross * cost_ratio[p.ProductKey], 2)
    online.append((order_no, 1, od.isoformat(), h, dd.isoformat() if dd <= ASAT else "", skey, int(p.ProductKey),
                   4 if p.IsDropShipItem == "Yes" else 3, f"{first[rng.integers(len(first))]} {last[rng.integers(len(last))]}",
                   "Online Team", 7 if disc else 0, "", qty, p.RetailPrice, disc, round(gross - disc, 2), cost, round(cost * 1.06, 2),
                   round(gross * .06, 2)))
sales = pd.concat([sales, pd.DataFrame(online, columns=cols)]).sort_values(["OrderDate", "OrderNumber", "OrderLine"])
sales.insert(0, "SalesLineKey", range(1, len(sales) + 1))
sales["OrderNumber"] = "SO" + sales.OrderNumber.astype(str)
sales.to_csv(f"{OUT}/Sales.csv", index=False)

# ---------------------------------------------------------------- Budget (store x day x channel)
act = sales.groupby(["OrderDate", "StoreKey", "ChannelKey"]).LineAmount.sum().reset_index()
act["m"] = act.OrderDate.str[:7]
mon = act.groupby(["m", "StoreKey", "ChannelKey"]).LineAmount.sum().reset_index()
mon["Budget"] = mon.LineAmount * rng.normal(1.03, .06, len(mon))     # budgets a little ahead of actuals on average
days_in = date_df.assign(m=date_df.DateKey.str[:7]).query("RelativeDate <= 0")
dw = days_in.DayOfWeekNumber.map(dict(enumerate(dow_factor, 1)))
days_in = days_in.assign(w=dw)
days_in["share"] = days_in.w / days_in.groupby("m").w.transform("sum")
bud = mon.merge(days_in[["DateKey", "m", "share"]], on="m")
bud["WrittenSalesBudget"] = (bud.Budget * bud.share).round(2)
bud["DeliveredSalesBudget"] = (bud.WrittenSalesBudget * rng.normal(.97, .04, len(bud))).round(2)
bud = bud[["DateKey", "StoreKey", "ChannelKey", "WrittenSalesBudget", "DeliveredSalesBudget"]]
bud = bud[bud.apply(lambda r: dt.date.fromisoformat(r.DateKey) <= open_until[r.StoreKey], axis=1)]
bud.to_csv(f"{OUT}/Budget.csv", index=False)

# ---------------------------------------------------------------- Inventory snapshot (weekly, last 26 weeks, Sunday)
snap_dates = [ASAT - dt.timedelta(days=(ASAT.weekday() + 1) % 7) - dt.timedelta(weeks=i) for i in range(26)][::-1]
inv = []
for s in store_df[store_df.StoreStatus == "Open"].itertuples():
    ranged = sellable.sample(frac=.7, random_state=int(s.StoreKey)).copy()
    abc = pd.qcut(ranged.Weight.rank(method="first") * rng.uniform(.6, 1.4, len(ranged)), [0, .5, .8, 1], labels=["C", "B", "A"]).astype(str)
    ranged["ABC"] = abc.to_numpy()
    base = {r.ProductKey: max(0, int(rng.poisson(3 if r.ABC == "A" else 2 if r.ABC == "B" else 1.2))) for r in ranged.itertuples()}
    for sd in snap_dates:
        for r in ranged.itertuples():
            if r.IsDropShipItem == "Yes" and rng.random() < .7: continue
            soh = max(0, base[r.ProductKey] + int(rng.integers(-1, 2)))
            if soh == 0 and rng.random() < (.06 if r.ABC == "A" else .2): continue
            dmg = int(rng.random() < .03) if soh else 0
            disp = min(soh - dmg, 1 if r.Category in ("LOUNGES", "DINING", "BEDROOM", "LIVING", "OUTDOOR") else 0)
            sold = min(soh - dmg - disp, int(rng.random() < .15))
            avail = soh - dmg - disp - sold
            inv.append((sd.isoformat(), s.StoreKey, r.ProductKey, r.ABC, r.ProductStatus, soh, avail, dmg, disp, sold,
                        round(r.RetailPrice * cost_ratio[r.ProductKey] * 1.06, 2)))
inv_df = pd.DataFrame(inv, columns=["SnapshotDate", "StoreKey", "ProductKey", "ABCValue", "ProductStatus", "StockOnHandQty",
                                    "AvailableQty", "DamagedQty", "DisplayQty", "SoldQty", "LandedUnitCost"])
inv_df.to_csv(f"{OUT}/InventorySnapshot.csv", index=False)

for f in sorted(os.listdir(OUT)):
    print(f"{f:28s} {os.path.getsize(os.path.join(OUT, f)) / 1e6:6.2f} MB  {sum(1 for _ in open(os.path.join(OUT, f))) - 1:>9,} rows")
