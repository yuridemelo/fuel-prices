#!/usr/bin/env python3
"""Local fuel prices from government data -> gas.json (bundled in both apps).
Prices are per US gallon in the local currency, the unit both apps store.
Lookup in the apps: places["city|CODE"], then places["CODE"], then places[""].
A place is {"g": gasoline, "e": ethanol (Brazil), "n": area name to show}."""
import csv, datetime, html, io, json, math, re, statistics, sys, unicodedata, urllib.request, zipfile
import xml.etree.ElementTree as ET
GAL = 3.785411784
def get(u):
    r = urllib.request.Request(u, headers={"User-Agent": "curl/8.0"})
    return urllib.request.urlopen(r, timeout=180).read()
def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()

def us():
    x = get("https://www.eia.gov/petroleum/gasdiesel/includes/gas_diesel_rss.xml").decode("latin-1")
    m = re.search(r"Data For (\d+)/(\d+)/(\d+)", x)
    date = datetime.date(2000 + int(m[3]), int(m[1]), int(m[2])).isoformat()
    body = x.split("Regular Gasoline Retail Price")[1].split("On-Highway Diesel")[0]
    v = {n.strip(): float(p) for p, n in re.findall(r"(\d\.\d{3})\s*\.+\s*([A-Za-z. ]+?)\s*<br", body)}
    states = {"AL":"Alabama","AK":"Alaska","AZ":"Arizona","AR":"Arkansas","CA":"California","CO":"Colorado","CT":"Connecticut","DE":"Delaware","DC":"District of Columbia","FL":"Florida","GA":"Georgia","HI":"Hawaii","ID":"Idaho","IL":"Illinois","IN":"Indiana","IA":"Iowa","KS":"Kansas","KY":"Kentucky","LA":"Louisiana","ME":"Maine","MD":"Maryland","MA":"Massachusetts","MI":"Michigan","MN":"Minnesota","MS":"Mississippi","MO":"Missouri","MT":"Montana","NE":"Nebraska","NV":"Nevada","NH":"New Hampshire","NJ":"New Jersey","NM":"New Mexico","NY":"New York","NC":"North Carolina","ND":"North Dakota","OH":"Ohio","OK":"Oklahoma","OR":"Oregon","PA":"Pennsylvania","RI":"Rhode Island","SC":"South Carolina","SD":"South Dakota","TN":"Tennessee","TX":"Texas","UT":"Utah","VT":"Vermont","VA":"Virginia","WA":"Washington","WV":"West Virginia","WI":"Wisconsin","WY":"Wyoming"}
    areas = {"New England":"CT ME MA NH RI VT","Central Atlantic":"DE DC MD NJ NY PA","Lower Atlantic":"FL GA NC SC VA WV",
             "Midwest":"IL IN IA KS KY MI MN MO NE ND SD OH OK TN WI","Gulf Coast":"AL AR LA MS NM TX",
             "Rocky Mountain":"CO ID MT UT WY","West Coast less California":"AK AZ HI NV OR WA CA"}
    places = {"": {"g": v["U.S."]}}
    for a, codes in areas.items():
        for c in codes.split(): places[c] = {"g": v[a], "n": a}
    for c, n in states.items():
        if n in v: places[c] = {"g": v[n], "n": n}
    for city, c in [("Boston","MA"),("Chicago","IL"),("Cleveland","OH"),("Denver","CO"),("Houston","TX"),("Los Angeles","CA"),("Miami","FL"),("New York City","NY"),("San Francisco","CA"),("Seattle","WA")]:
        places[norm(city) + "|" + c] = {"g": v[city], "n": city}
    places["new york|NY"] = places["new york city|NY"]
    for b in "brooklyn queens bronx manhattan".split() + ["staten island", "the bronx"]: places[b + "|NY"] = places["new york|NY"]
    reg = {norm(n): c for c, n in states.items()} | {c.lower(): c for c in states}
    reg |= {"washington dc": "DC", "washington d c": "DC", "d c": "DC"}
    assert len(places) > 60
    return {"date": date, "source": "U.S. EIA", "regions": reg, "places": places}

def br():
    t = get("https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/qus/ultimas-4-semanas-gasolina-etanol.csv").decode("utf-8-sig")
    rows = []
    for r in csv.DictReader(io.StringIO(t), delimiter=";"):
        f = {"GASOLINA": "g", "ETANOL": "e"}.get(r["Produto"])
        if f: rows.append((datetime.datetime.strptime(r["Data da Coleta"], "%d/%m/%Y").date(), r["Estado - Sigla"], norm(r["Municipio"]), f, float(r["Valor de Venda"].replace(",", "."))))
    last = max(r[0] for r in rows); since = last - datetime.timedelta(days=13)      # two weeks: enough stations per city
    b = {}
    for d, uf, city, f, p in rows:
        if d >= since:
            for k in (f"{city}|{uf}", uf, ""): b.setdefault(k, {}).setdefault(f, []).append(p)
    places = {}
    for k, v in b.items():
        o = {f: round(statistics.mean(p) * GAL, 3) for f, p in v.items() if len(p) >= 5}
        if "g" in o: places[k] = o
    uf = {"AC":"Acre","AL":"Alagoas","AP":"Amapá","AM":"Amazonas","BA":"Bahia","CE":"Ceará","DF":"Distrito Federal","ES":"Espírito Santo","GO":"Goiás","MA":"Maranhão","MT":"Mato Grosso","MS":"Mato Grosso do Sul","MG":"Minas Gerais","PA":"Pará","PB":"Paraíba","PR":"Paraná","PE":"Pernambuco","PI":"Piauí","RJ":"Rio de Janeiro","RN":"Rio Grande do Norte","RS":"Rio Grande do Sul","RO":"Rondônia","RR":"Roraima","SC":"Santa Catarina","SP":"São Paulo","SE":"Sergipe","TO":"Tocantins"}
    reg = {norm(n): c for c, n in uf.items()} | {c.lower(): c for c in uf} | {"federal district": "DF"}
    reg |= {"state of " + norm(n): c for c, n in uf.items()}
    return {"date": last.isoformat(), "source": "ANP", "regions": reg, "places": places}

def ca():
    z = zipfile.ZipFile(io.BytesIO(get("https://www150.statcan.gc.ca/n1/tbl/csv/18100001-eng.zip")))
    rows = [r for r in csv.DictReader(io.TextIOWrapper(z.open("18100001.csv"), "utf-8-sig"))
            if r["Type of fuel"] == "Regular unleaded gasoline at self service filling stations" and r["VALUE"]]
    last = max(r["REF_DATE"] for r in rows); v = {r["GEO"]: round(float(r["VALUE"]) / 100 * GAL, 3) for r in rows if r["REF_DATE"] == last}
    prov = {"NL":("Newfoundland and Labrador","St. John's"),"PE":("Prince Edward Island","Charlottetown"),"NS":("Nova Scotia","Halifax"),"NB":("New Brunswick","Saint John"),"QC":("Quebec","Montréal"),"ON":("Ontario","Toronto"),"MB":("Manitoba","Winnipeg"),"SK":("Saskatchewan","Regina"),"AB":("Alberta","Calgary"),"BC":("British Columbia","Vancouver"),"YT":("Yukon","Whitehorse"),"NT":("Northwest Territories","Yellowknife")}
    places = {"": {"g": v["Canada"]}}
    for geo, p in v.items():
        if geo == "Canada": continue
        city, _, rest = geo.partition(", ")
        c = next(k for k, (n, _) in prov.items() if rest.startswith(n))
        for one in re.split(r" and |-", city): places[f"{norm(one)}|{c}"] = {"g": p, "n": one}
        if city.startswith(prov[c][1]): places[c] = {"g": p, "n": prov[c][1]}
    places["gatineau|QC"] = {"g": places["ottawa|ON"]["g"], "n": "Ottawa"}
    y, m = map(int, last.split("-")); end = datetime.date(y + m // 12, m % 12 + 1, 1) - datetime.timedelta(days=1)
    reg = {norm(n): c for c, (n, _) in prov.items()} | {c.lower(): c for c in prov}
    assert set(prov) <= set(places)
    return {"date": end.isoformat(), "source": "Statistics Canada", "regions": reg, "places": places}

def mx():
    B = "https://publicacionexterna.azurewebsites.net/publicaciones/"
    price = {}
    for p in ET.fromstring(get(B + "prices")):
        for g in p.findall("gas_price"):
            if g.get("type") == "regular" and 12 < float(g.text) < 45: price[p.get("place_id")] = float(g.text)
    pts = []
    for p in ET.fromstring(get(B + "places")):
        try: lo, la = float(p.find("location/x").text), float(p.find("location/y").text)
        except Exception: continue
        if p.get("place_id") in price: pts.append((la, lo, price[p.get("place_id")]))
    cities = [("Ciudad de México","CMX",19.43,-99.13),("Guadalajara","JAL",20.67,-103.35),("Zapopan","JAL",20.72,-103.39),("Puerto Vallarta","JAL",20.65,-105.23),("Monterrey","NLE",25.67,-100.31),("Puebla","PUE",19.04,-98.20),("Tijuana","BCN",32.51,-117.02),("Mexicali","BCN",32.63,-115.45),("León","GUA",21.12,-101.68),("Ciudad Juárez","CHH",31.70,-106.43),("Chihuahua","CHH",28.63,-106.08),("Torreón","COA",25.54,-103.41),("Saltillo","COA",25.42,-100.99),("Querétaro","QUE",20.59,-100.39),("San Luis Potosí","SLP",22.15,-100.98),("Mérida","YUC",20.97,-89.62),("Cancún","ROO",21.16,-86.85),("Playa del Carmen","ROO",20.63,-87.08),("Aguascalientes","AGU",21.88,-102.29),("Hermosillo","SON",29.07,-110.96),("Culiacán","SIN",24.80,-107.39),("Mazatlán","SIN",23.24,-106.41),("Acapulco","GRO",16.86,-99.88),("Morelia","MIC",19.70,-101.19),("Veracruz","VER",19.17,-96.13),("Xalapa","VER",19.54,-96.92),("Villahermosa","TAB",17.99,-92.93),("Tuxtla Gutiérrez","CHP",16.75,-93.12),("Oaxaca","OAX",17.06,-96.72),("Toluca","MEX",19.29,-99.65),("Cuernavaca","MOR",18.92,-99.23),("Durango","DUR",24.02,-104.67),("Reynosa","TAM",26.09,-98.28),("Tampico","TAM",22.25,-97.87),("La Paz","BCS",24.14,-110.31),("Cabo San Lucas","BCS",22.89,-109.92)]
    places = {"": {"g": round(statistics.mean(p for *_, p in pts) * GAL, 3)}}
    for n, c, la, lo in cities:
        near = [p for a, o, p in pts if math.hypot((a - la) * 111, (o - lo) * 111 * math.cos(math.radians(la))) < 15]
        if len(near) >= 10: places[f"{norm(n)}|"] = {"g": round(statistics.mean(near) * GAL, 3), "n": n}
    for a, b in [("mexico city","ciudad de mexico"),("cdmx","ciudad de mexico"),("juarez","ciudad juarez"),("oaxaca de juarez","oaxaca"),("santiago de queretaro","queretaro"),("leon de los aldama","leon"),("heroica veracruz","veracruz"),("acapulco de juarez","acapulco")]:
        if b + "|" in places: places[a + "|"] = places[b + "|"]
    return {"date": datetime.date.today().isoformat(), "source": "CNE México", "regions": {}, "places": places}

if __name__ == "__main__":
    import os
    path = sys.argv[1] if len(sys.argv) > 1 else "gas.json"
    out = json.load(open(path)) if os.path.exists(path) else {}
    failed = []
    for code, f in (("US", us), ("BR", br), ("CA", ca), ("MX", mx)):
        try:
            new = f(); p = new["places"]; now = p[""]["g"]
            old = out.get(code, {}).get("places", {}).get("", {}).get("g", now)
            # A jump this big is a broken file, not the market. Keep last week's.
            if not 0.6 < now / old < 1.6: raise ValueError(f"national price {old} -> {now}")
            out[code] = new
            print(code, new["date"], len(p), "places, national", round(now, 2), "per gallon")
        except Exception as e:
            failed.append(code); print(code, "FAILED, kept the last one:", e)
    json.dump(out, open(path, "w"), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if failed: sys.exit("Failed: " + ", ".join(failed))
