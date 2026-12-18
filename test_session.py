import asyncio

from main import agent

CSV = """nom,ville,ventes
Alice,Paris,120
Bob,Lyon,80
Chloe,Paris,45
David,Marseille,60
Eva,Lyon,95"""


async def main() -> None:
    session = await agent.start_session()
    try:
        first = await session.run(
            "Voici le contenu d'un CSV (nom: ventes_q4). Charge-le puis confirme combien il contient de lignes.\n" + CSV
        )
        print("Q1 ->", getattr(first, "text", first))
        second = await session.run("Et maintenant ? Donne-moi la moyenne des ventes de la ville qui a la somme la plus élevée.")
        print("Q2 ->", getattr(second, "text", second))
    finally:
        await session.cancel()


asyncio.run(main())
