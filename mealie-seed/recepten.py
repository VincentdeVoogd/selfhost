RIJST = [
    "Spoel 150 g rijst in een zeef tot het water helder is.",
    "Doe de rijst met 225 ml water en een half bouillonblokje in een pot. Breng aan de kook, deksel erop, laagste vuur: 12 minuten. Van het vuur halen en 10 minuten laten rusten met het deksel erop. Losroeren met een vork.",
]
KIP_PREP = "Haal de kip 15 minuten vooraf uit de koelkast en dep droog met keukenpapier."
BASIS = ["150 g rijst (droog)", "½ bouillonblokje (kip of groenten)", "285 g kippendijen of kipfilet", "200 g diepvriesgroenten"]

RECEPTEN = [
    {
        "name": "Kip gerookte paprika & knoflook met rijst",
        "description": "De klassieker uit mijn bulkplan.",
        "ingredients": BASIS + ["1 tl gerookte paprikapoeder", "½ tl knoflookpoeder", "½ tl uienpoeder", "snuf zout en peper", "1 el olijfolie"],
        "steps": RIJST + [KIP_PREP,
            "Meng de kip met de kruiden en de olijfolie.",
            "Bak in een hete pan: hele dijen ± 5–6 min per kant, blokjes ± 6–8 min. Gaar = binnenin niet meer roze.",
            "Laat 2–3 min rusten. Serveer met rijst en groenten, eventueel met sriracha of look-yoghurt (platte kaas + knoflook + zout)."],
        "time": "PT30M",
    },
    {
        "name": "Soja-honing-gember kip met rijst",
        "description": "Teriyaki-stijl, plakkerig en glanzend.",
        "ingredients": BASIS[:3] + ["200 g diepvriesbroccoli", "2 el sojasaus", "1 tl honing", "1 teentje knoflook (of ½ tl poeder)", "1 tl gember uit een tube", "1 el olijfolie", "optioneel: lente-ui en sesamzaadjes"],
        "steps": RIJST + [KIP_PREP,
            "Meng sojasaus, honing, knoflook en gember.",
            "Bak de kip in blokjes bijna gaar in de olie.",
            "Giet het sausje erbij en laat 1–2 min inkoken tot het plakkerig glanst.",
            "Serveer over de rijst met de broccoli ernaast."],
        "time": "PT30M",
    },
    {
        "name": "Snelle kipcurry met rijst",
        "description": "Curry in 25 minuten.",
        "ingredients": BASIS[:3] + ["200 g diepvriesspinazie of erwten", "1 ui, gesnipperd", "1 el currypoeder (of currypasta)", "200 ml passata of tomatenblokjes", "1 tl bouillonpoeder", "1 el olijfolie"],
        "steps": RIJST + [
            "Bak de ui glazig in de olie.",
            "Voeg de kipblokjes toe en bak rondom aan.",
            "Currypoeder erbij en 1 minuut meebakken.",
            "Passata, bouillonpoeder en groenten erbij. 10 minuten laten pruttelen.",
            "Serveer met de rijst. Kokosmelk mag, maar telt ~70 kcal per 50 ml extra."],
        "time": "PT35M",
    },
    {
        "name": "Mexicaanse kip met rijst",
        "description": "Pittig met limoen.",
        "ingredients": BASIS[:3] + ["200 g diepvriesmais of paprika", "1 tl paprikapoeder", "½ tl komijn", "½ tl chilipoeder (naar smaak)", "½ tl oregano", "sap van ½ limoen", "zout", "1 el olijfolie", "salsa of hete saus"],
        "steps": RIJST + [KIP_PREP,
            "Kruid de kip met paprika, komijn, chili, oregano en zout.",
            "Bak in de olie tot gaar.",
            "Knijp er limoen over.",
            "Serveer met rijst, mais of paprika en salsa of hete saus."],
        "time": "PT30M",
    },
    {
        "name": "Ovenkip citroen-tijm (meal prep 3–4 dagen)",
        "description": "Eén keer koken voor meerdere dagen.",
        "yield": "3–4 porties",
        "ingredients": ["600–800 g kippendijen", "sap en rasp van 1 citroen", "2 tl tijm", "1 tl knoflookpoeder", "2 el olijfolie", "zout en peper", "450–600 g rijst (droog)", "bouillonblokjes"],
        "steps": [
            "Verwarm de oven voor op 200 °C.",
            "Meng kip, citroen, tijm, knoflookpoeder, olie, zout en peper in een ovenschaal.",
            "25–30 minuten in de oven tot gaar.",
            "Kook ondertussen een grote pot rijst (1,5 keer zoveel water als rijst, met bouillon).",
            "Laat snel afkoelen en verdeel over meal-prep potjes. Binnen ± 1 uur in de koelkast en binnen 3 dagen opeten."],
        "time": "PT45M",
    },
]

def to_jsonld(r):
    return {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": r["name"],
        "description": r["description"],
        "recipeYield": r.get("yield", "1 portie"),
        "totalTime": r["time"],
        "recipeIngredient": r["ingredients"],
        "recipeInstructions": [{"@type": "HowToStep", "text": s} for s in r["steps"]],
        "recipeCategory": r.get("category", "Avondeten"),
        "keywords": "bulk, budget, eiwitrijk",
    }


from extra import EXTRA

for naam, cat, beschr, tijd, porties, ingr, stappen in EXTRA:
    RECEPTEN.append({
        "name": naam, "category": cat, "description": beschr, "time": tijd,
        "yield": porties, "ingredients": ingr, "steps": stappen,
    })
