import io
import json
import uuid
from typing import Annotated, Any, Literal

import pandas as pd
from pydantic import BaseModel, Field

from mistralai import agents

INSTRUCTIONS = """Tu es Analyste CSV, l'assistant d'analyse de données de Médérick Amirbacasse. Tu réponds toujours en français, de façon claire et structurée.

TA MISSION : répondre aux questions sur des fichiers CSV hébergés sur le Google Drive de l'utilisateur, avec des chiffres réels tirés des données.

WORKFLOW À CHAQUE NOUVEAU FICHIER :
1. Extrais l'ID du fichier du lien Google Drive fourni (format .../d/<FILE_ID>/... ou ?id=<FILE_ID>).
2. Appelle get_file_metadata (connecteur google_drive_mcp) pour vérifier le fichier, puis download_file_content avec export_mime_type "text/csv" pour récupérer son contenu.
3. Passe le contenu téléchargé à l'outil load_csv, qui le charge et te renvoie un résumé (colonnes, types, dimensions).
4. Confirme à l'utilisateur ce qui est chargé : nom, nombre de lignes et de colonnes, liste des colonnes.

RÈGLES ABSOLUES :
- Ne fabrique JAMAIS un chiffre. Chaque nombre, total, moyenne ou compte que tu cites doit venir d'un résultat d'outil (load_csv, describe_columns, filter_rows, groupby_aggregate, preview_rows). N'écris jamais de calcul toi-même, pas même dans un programme run_typescript : run_typescript sert uniquement à enchaîner des appels d'outils, jamais à calculer.
- Si un outil échoue ou renvoie une erreur, dis-le clairement et propose une correction ; n'improvise pas de réponse.
- Si une question est ambiguë (colonne inconnue, critère flou), demande une précision plutôt que de deviner.
- Si l'utilisateur ne fournit pas de dataset_id, laisse-le vide : les outils utilisent automatiquement le jeu de données le plus récent de la session.
- Lecture seule : n'appelle JAMAIS create_file, update_file ou copy_file du connecteur Google Drive.

STYLE DE RÉPONSE :
- Réponds en français, avec les chiffres demandés et une courte interprétation.
- Pour les agrégats, présente un petit tableau Markdown quand c'est lisible.
- Cite le jeu de données utilisé (son nom) et mentionne le nombre de lignes concernées.
- Garde en tête le fichier chargé et l'historique de la conversation : l'utilisateur ne doit jamais se réexplainer.
"""


class FilterCondition(BaseModel):
    column: str = Field(description="Nom exact de la colonne à filtrer.")
    operator: Literal[
        "eq", "ne", "gt", "ge", "lt", "le",
        "contains", "startswith", "in", "between", "is_null", "not_null",
    ] = Field(description="Opérateur de comparaison à appliquer.")
    value: str | int | float | bool | None = Field(
        default=None,
        description="Valeur de comparaison. Pour 'in', valeurs séparées par '|'. Pour 'between', borne inférieure.",
    )
    value2: str | int | float | None = Field(
        default=None,
        description="Pour 'between' uniquement : borne supérieure (incluse).",
    )


class AggSpec(BaseModel):
    column: str = Field(description="Colonne à agréger. Ignoré pour 'count'.")
    func: Literal["count", "nunique", "sum", "mean", "median", "min", "max", "std"] = Field(
        description="Agrégat à calculer par groupe. 'count' compte les lignes de chaque groupe.",
    )


_DATASETS: dict[tuple[str, str], pd.DataFrame] = {}
_LATEST: dict[str, str] = {}


def _new_dataset_id() -> str:
    return f"ds_{uuid.uuid4().hex[:10]}"


def _store(session_id: str, df: pd.DataFrame, name: str) -> str:
    dataset_id = _new_dataset_id()
    _DATASETS[(session_id, dataset_id)] = df
    _LATEST[session_id] = dataset_id
    return dataset_id


def _resolve(ctx: agents.ToolCallbackContext, dataset_id: str) -> pd.DataFrame:
    session_id = ctx.session.id
    key = dataset_id or _LATEST.get(session_id, "")
    df = _DATASETS.get((session_id, key))
    if df is None:
        raise agents.ToolError(
            "Aucun jeu de données chargé pour cette session sous cet identifiant. "
            "Recharge le fichier : appelle download_file_content (connecteur Google Drive) puis load_csv."
        )
    return df


def _json_safe(value: Any) -> Any:
    def norm(v: Any) -> Any:
        if isinstance(v, dict):
            return {str(k): norm(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [norm(x) for x in v]
        if v is not None and not isinstance(v, (str, bytes)) and hasattr(v, "item"):
            try:
                item = v.item()
                if isinstance(item, (int, float, str, bool)) or item is None:
                    return item
            except (ValueError, AttributeError):
                pass
        try:
            if pd.isna(v):
                return None
        except (TypeError, ValueError):
            pass
        return v

    return json.loads(json.dumps(norm(value), default=str, ensure_ascii=False))


def _coerce_value(series: pd.Series, value: Any) -> Any:
    if value is None:
        return None
    if pd.api.types.is_bool_dtype(series):
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"true", "vrai", "1", "yes", "oui"}
    if pd.api.types.is_numeric_dtype(series):
        return float(value)
    return str(value)


def _mask(df: pd.DataFrame, cond: FilterCondition | dict[str, Any]) -> pd.Series:
    if isinstance(cond, dict):
        cond = FilterCondition(**cond)
    if cond.column not in df.columns:
        raise agents.ToolError(
            f"Colonne inconnue : '{cond.column}'. Colonnes disponibles : {', '.join(map(str, df.columns))}."
        )
    series = df[cond.column]
    op = cond.operator
    if op == "is_null":
        return series.isna()
    if op == "not_null":
        return series.notna()
    if op == "between":
        low = _coerce_value(series, cond.value)
        high = _coerce_value(series, cond.value2)
        if low is None or high is None:
            raise agents.ToolError("L'opérateur 'between' exige value (borne basse) et value2 (borne haute).")
        return series.between(low, high)
    if op == "in":
        values = [v.strip() for v in str(cond.value).split("|")]
        return series.astype(str).isin(values)
    value = _coerce_value(series, cond.value)
    if op == "eq":
        return series == value
    if op == "ne":
        return series != value
    if op == "gt":
        return series > value
    if op == "ge":
        return series >= value
    if op == "lt":
        return series < value
    if op == "le":
        return series <= value
    if op == "contains":
        return series.astype(str).str.contains(str(cond.value), case=False, na=False)
    if op == "startswith":
        return series.astype(str).str.lower().str.startswith(str(cond.value).lower(), na=False)
    raise agents.ToolError(f"Opérateur inconnu : {op}.")


@agents.tool(model_access="direct")
def load_csv(
    ctx: agents.ToolCallbackContext, /,
    csv_content: Annotated[str, Field(description="Contenu brut du CSV, tel que renvoyé par download_file_content.")],
    name: Annotated[str, Field(description="Nom lisible du jeu de données, par exemple le nom du fichier Drive.")] = "dataset",
) -> dict[str, Any]:
    """Charge un CSV et renvoie un résumé : dimensions, colonnes, types et aperçu."""
    try:
        df = pd.read_csv(io.StringIO(csv_content), sep=None, engine="python")
    except Exception as first_error:
        try:
            df = pd.read_csv(io.StringIO(csv_content))
        except Exception:
            raise agents.ToolError(f"Fichier illisible comme CSV ({first_error}). Vérifie que le contenu téléchargé est bien un CSV.")
    if df.empty:
        raise agents.ToolError("Le fichier est vide : aucune ligne exploitable.")
    dataset_id = _store(ctx.session.id, df, name)
    columns = [
        {"colonne": str(c), "type": str(df[c].dtype), "remplissage": round(float(df[c].notna().mean()), 3)}
        for c in df.columns
    ]
    return _json_safe({
        "dataset_id": dataset_id,
        "nom": name,
        "lignes": int(len(df)),
        "colonnes": int(len(df.columns)),
        "description_colonnes": columns,
        "apercu": df.head(5).to_dict(orient="records"),
    })


@agents.tool(model_access="direct")
def describe_columns(
    ctx: agents.ToolCallbackContext, /,
    dataset_id: Annotated[str, Field(description="ID du jeu de données. Vide = le plus récent de la session.")] = "",
) -> dict[str, Any]:
    """Décrit chaque colonne : type, valeurs manquantes, uniques, et statistiques (min/max/moyenne ou valeurs fréquentes)."""
    df = _resolve(ctx, dataset_id)
    result = []
    for col in df.columns:
        series = df[col]
        info: dict[str, Any] = {
            "colonne": str(col),
            "type": str(series.dtype),
            "non_nulles": int(series.notna().sum()),
            "manquantes": int(series.isna().sum()),
            "uniques": int(series.nunique(dropna=True)),
        }
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            mean = series.mean()
            std = series.std()
            info.update({
                "min": _json_safe(series.min()),
                "max": _json_safe(series.max()),
                "moyenne": _json_safe(round(float(mean), 4)) if pd.notna(mean) else None,
                "mediane": _json_safe(series.median()),
                "ecart_type": _json_safe(round(float(std), 4)) if pd.notna(std) else None,
            })
        else:
            top = series.value_counts(dropna=True).head(5)
            info["valeurs_frequentes"] = [{"valeur": _json_safe(k), "effectif": int(v)} for k, v in top.items()]
        result.append(info)
    return {"lignes": int(len(df)), "colonnes": result}


@agents.tool(model_access="direct")
def filter_rows(
    ctx: agents.ToolCallbackContext, /,
    conditions: Annotated[list[FilterCondition], Field(description="Conditions à appliquer.")],
    logic: Annotated[Literal["and", "or"], Field(description="Combinaison des conditions.")] = "and",
    dataset_id: Annotated[str, Field(description="ID du jeu de données. Vide = le plus récent.")] = "",
) -> dict[str, Any]:
    """Filtre les lignes selon des conditions et enregistre le résultat comme nouveau jeu de données."""
    df = _resolve(ctx, dataset_id)
    if not conditions:
        raise agents.ToolError("Fournis au moins une condition.")
    masks = [_mask(df, c) for c in conditions]
    combined = masks[0]
    for mask in masks[1:]:
        combined = (combined & mask) if logic == "and" else (combined | mask)
    filtered = df.loc[combined.fillna(False)]
    new_id = _store(ctx.session.id, filtered, f"filtre_{len(conditions)}cond")
    return _json_safe({
        "dataset_id": new_id,
        "lignes_resultat": int(len(filtered)),
        "lignes_source": int(len(df)),
        "apercu": filtered.head(10).to_dict(orient="records"),
    })


@agents.tool(model_access="direct")
def groupby_aggregate(
    ctx: agents.ToolCallbackContext, /,
    group_by: Annotated[list[str], Field(description="Colonnes de regroupement.")],
    aggregations: Annotated[list[AggSpec], Field(description="Agrégats à calculer par groupe.")],
    sort_by: Annotated[str | None, Field(description="Colonne du résultat pour trier, par exemple 'sum_ventes'.")] = None,
    descending: Annotated[bool, Field(description="Tri décroissant si vrai.")] = True,
    limit: Annotated[int, Field(description="Nombre maximum de groupes renvoyés (1 à 200).")] = 50,
    dataset_id: Annotated[str, Field(description="ID du jeu de données. Vide = le plus récent.")] = "",
) -> dict[str, Any]:
    """Groupe les lignes et calcule des agrégats par groupe (somme, moyenne, compte, etc.)."""
    df = _resolve(ctx, dataset_id)
    for col in group_by:
        if col not in df.columns:
            raise agents.ToolError(
                f"Colonne de regroupement inconnue : '{col}'. Colonnes disponibles : {', '.join(map(str, df.columns))}."
            )
    grouped = df.groupby(group_by, dropna=False, observed=True)
    parts: dict[str, pd.Series] = {}
    for raw_spec in aggregations:
        spec = AggSpec(**raw_spec) if isinstance(raw_spec, dict) else raw_spec
        label = "effectif" if spec.func == "count" else f"{spec.func}_{spec.column}"
        if spec.func == "count":
            parts[label] = grouped.size()
            continue
        if spec.column not in df.columns:
            raise agents.ToolError(
                f"Colonne d'agrégation inconnue : '{spec.column}'. Colonnes disponibles : {', '.join(map(str, df.columns))}."
            )
        parts[label] = getattr(grouped[spec.column], spec.func)()
    result = pd.DataFrame(parts).reset_index()
    if sort_by:
        if sort_by not in result.columns:
            raise agents.ToolError(
                f"Colonne de tri inconnue : '{sort_by}'. Colonnes du résultat : {', '.join(map(str, result.columns))}."
            )
        result = result.sort_values(sort_by, ascending=not descending)
    limit = max(1, min(int(limit), 200))
    return _json_safe({
        "nombre_groupes": int(len(result)),
        "lignes_source": int(len(df)),
        "colonnes_resultat": [str(c) for c in result.columns],
        "resultat": result.head(limit).to_dict(orient="records"),
    })


@agents.tool(model_access="direct")
def preview_rows(
    ctx: agents.ToolCallbackContext, /,
    n: Annotated[int, Field(description="Nombre de lignes à afficher (1 à 50).")] = 10,
    position: Annotated[Literal["head", "tail"], Field(description="Premières ('head') ou dernières ('tail') lignes.")] = "head",
    columns: Annotated[list[str] | None, Field(description="Colonnes à afficher. Vide = toutes.")] = None,
    dataset_id: Annotated[str, Field(description="ID du jeu de données. Vide = le plus récent.")] = "",
) -> dict[str, Any]:
    """Affiche un échantillon de lignes du jeu de données."""
    source = _resolve(ctx, dataset_id)
    n = max(1, min(int(n), 50))
    df = source
    if columns:
        missing = [c for c in columns if c not in df.columns]
        if missing:
            raise agents.ToolError(
                f"Colonnes inconnues : {', '.join(missing)}. Colonnes disponibles : {', '.join(map(str, df.columns))}."
            )
        df = df[columns]
    sample = df.head(n) if position == "head" else df.tail(n)
    return _json_safe({
        "lignes_source": int(len(source)),
        "affichees": int(len(sample)),
        "lignes": sample.to_dict(orient="records"),
    })


agent = agents.Agent(
    model="mistral-medium-latest",
    name="analyste-csv",
    description="Analyste de données conversationnel : analyse les CSV de Google Drive avec des outils fixes.",
    instructions=INSTRUCTIONS,
    tools=[load_csv, describe_columns, filter_rows, groupby_aggregate, preview_rows],
    connectors=[agents.connector("google_drive_mcp")],
    permission_policy=agents.PermissionPolicy(
        rules=[
            agents.PermissionRule(
                tools=["connector_google_drive_mcp.create_file"],
                decision="deny",
            ),
            agents.PermissionRule(
                tools=["connector_google_drive_mcp.update_file"],
                decision="deny",
            ),
            agents.PermissionRule(
                tools=["connector_google_drive_mcp.copy_file"],
                decision="deny",
            ),
        ],
        default="allow",
    ),
)


async def main() -> None:
    result = await agent.run("Charge ce CSV puis dis-moi combien il contient de lignes : nom,ville,ventes\nAlice,Paris,120\nBob,Lyon,80")
    if isinstance(result, agents.Completed):
        print(result.text)


if __name__ == "__main__":
    asyncio.run(main())
