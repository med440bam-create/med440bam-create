import asyncio
import inspect

from main import load_csv, describe_columns, filter_rows, groupby_aggregate, preview_rows, _DATASETS, _LATEST

CSV = """produit,region,mois,unites,prix_unitaire
Laptop A,Nord,Jan,10,899.99
Laptop A,Sud,Fev,5,899.99
Souris,Nord,Jan,100,19.5
Clavier,Sud,Fev,40,45.0
Ecran,Nord,Mars,15,199.99
Laptop A,Nord,Mars,3,899.99
"""


async def call_tool(fn, *a, **k):
    r = fn(*a, **k)
    return await r if inspect.isawaitable(r) else r


async def main() -> None:
    loaded = await call_tool(load_csv,CSV, name="ventes_test")
    print("load_csv:", loaded["lignes"], "lignes,", loaded["colonnes"], "colonnes, id", loaded["dataset_id"])
    assert loaded["lignes"] == 6 and loaded["colonnes"] == 5
    assert loaded["dataset_id"] == _LATEST["local"]

    desc = await call_tool(describe_columns, )
    unites = next(c for c in desc["colonnes"] if c["colonne"] == "unites")
    print("describe_columns unites:", {k: unites[k] for k in ("min", "max", "moyenne", "mediane")})
    assert unites["min"] == 3 and unites["max"] == 100
    produit = next(c for c in desc["colonnes"] if c["colonne"] == "produit")
    assert produit["valeurs_frequentes"][0]["valeur"] == "Laptop A"

    filtered = await call_tool(filter_rows, conditions=[{"column": "region", "operator": "eq", "value": "Nord"}])
    print("filter_rows Nord:", filtered["lignes_resultat"], "lignes")
    assert filtered["lignes_resultat"] == 4
    nord_unites = sum(r["unites"] for r in filtered["apercu"])
    print("unites Nord (somme des lignes filtrées):", nord_unites)
    assert nord_unites == 128

    agg = await call_tool(groupby_aggregate, 
        group_by=["produit"],
        aggregations=[{"column": "unites", "func": "sum"}, {"column": "unites", "func": "mean"}],
        sort_by="sum_unites",
    )
    print("groupby (sur jeu filtré Nord):", [(r["produit"], r["sum_unites"]) for r in agg["resultat"]])
    laptop = next(r for r in agg["resultat"] if r["produit"] == "Laptop A")
    assert laptop["sum_unites"] == 13
    assert agg["resultat"][0]["produit"] == "Souris"

    agg_all = await call_tool(groupby_aggregate, 
        group_by=["produit"],
        aggregations=[{"column": "unites", "func": "sum"}],
        dataset_id=loaded["dataset_id"],
        sort_by="sum_unites",
    )
    print("groupby (jeu complet):", [(r["produit"], r["sum_unites"]) for r in agg_all["resultat"]])
    laptop_all = next(r for r in agg_all["resultat"] if r["produit"] == "Laptop A")
    assert laptop_all["sum_unites"] == 18

    filtered_or = await call_tool(filter_rows, 
        conditions=[
            {"column": "region", "operator": "eq", "value": "Sud"},
            {"column": "produit", "operator": "eq", "value": "Ecran"},
        ],
        logic="or",
        dataset_id=loaded["dataset_id"],
    )
    print("filter_rows or:", filtered_or["lignes_resultat"])
    assert filtered_or["lignes_resultat"] == 3

    contains = await call_tool(filter_rows, conditions=[{"column": "produit", "operator": "contains", "value": "laptop"}], dataset_id=loaded["dataset_id"])
    assert contains["lignes_resultat"] == 3, contains["lignes_resultat"]

    between = await call_tool(filter_rows, conditions=[{"column": "prix_unitaire", "operator": "between", "value": 40, "value2": 200}], dataset_id=loaded["dataset_id"])
    print("filter_rows between 40..200:", between["lignes_resultat"])
    assert between["lignes_resultat"] == 2

    tail = await call_tool(preview_rows, n=2, position="tail", columns=["produit", "unites"])
    print("preview tail:", tail["lignes"])

    try:
        await call_tool(groupby_aggregate, group_by=["inexistant"], aggregations=[{"column": "unites", "func": "sum"}])
        raise AssertionError("devait échouer")
    except Exception as e:
        print("erreur colonne inconnue (attendu):", type(e).__name__)

    try:
        await call_tool(describe_columns, dataset_id="ds_inexistant")
        raise AssertionError("devait échouer")
    except Exception as e:
        print("erreur dataset inconnu (attendu):", type(e).__name__)

    print("TOUS LES TESTS PASSENT")


asyncio.run(main())
