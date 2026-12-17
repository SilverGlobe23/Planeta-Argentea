#!/usr/bin/env python3
"""Motor de simulação do planeta Argênia.

Um ciclo representa um período de anos (mais longo na pré-história e mais
curto conforme a civilização fica complexa). Os habitantes decidem por
conta própria a partir de traços, ambiente, tecnologia e escassez.
Intervenções do Capitão entram pela fila em data/interventions.json e são
aplicadas no início do ciclo seguinte.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "data" / "state.json"
INTERVENTIONS_PATH = ROOT / "data" / "interventions.json"
README_PATH = ROOT / "README.md"
MAP_PATH = ROOT / "assets" / "mapa.svg"
HISTORY_PATH = ROOT / "history" / "log.md"


def clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def fmt_year(year: int) -> str:
    if year < 0:
        return f"{abs(year):,}".replace(",", ".") + " a.C."
    return f"{year} d.C."


def fmt_num(value: float) -> str:
    return f"{int(round(value)):,}".replace(",", ".")


def era_for_year(year: int) -> str:
    if year < -8000:
        return "Era da Pedra"
    if year < -3000:
        return "Neolítico"
    if year < -1200:
        return "Idade do Bronze"
    if year < 500:
        return "Antiguidade"
    if year < 1500:
        return "Era Medieval"
    if year < 1800:
        return "Era Moderna"
    return "Era Contemporânea"


def step_years(year: int) -> int:
    if year < -8000:
        return 400
    if year < -3000:
        return 200
    if year < 0:
        return 100
    if year < 1500:
        return 50
    if year < 1800:
        return 25
    return 5


TECHS = [
    {"id": "linguagem", "nome": "linguagem", "req": []},
    {"id": "fogo", "nome": "fogo controlado", "req": []},
    {"id": "ferramentas_pedra", "nome": "ferramentas de pedra", "req": []},
    {"id": "arte_rupestre", "nome": "arte rupestre", "ano_min": -10500, "req": ["linguagem"]},
    {"id": "arco_e_flecha", "nome": "arco e flecha", "ano_min": -9500, "req": ["ferramentas_pedra"]},
    {"id": "ceramica", "nome": "cerâmica", "ano_min": -7500, "req": ["fogo"]},
    {"id": "agricultura", "nome": "agricultura", "ano_min": -9000, "req": ["ferramentas_pedra"],
     "bioma": {"rio": 0.16, "planicie": 0.10, "floresta": 0.04}},
    {"id": "domesticacao", "nome": "domesticação de animais", "ano_min": -8500, "req": ["linguagem"],
     "bioma": {"planicie": 0.16, "rio": 0.08, "montanha": 0.05}},
    {"id": "aldeia_permanente", "nome": "aldeia permanente",
     "req": ["agricultura"]},
    {"id": "tecelagem", "nome": "tecelagem", "ano_min": -6500, "req": ["ceramica"]},
    {"id": "roda", "nome": "roda", "ano_min": -3800, "req": ["aldeia_permanente"]},
    {"id": "navegacao", "nome": "navegação", "ano_min": -4500, "req": ["ferramentas_pedra"],
     "bioma": {"costa": 0.20, "ilha": 0.18, "rio": 0.08}},
    {"id": "bronze", "nome": "bronze", "ano_min": -3400, "req": ["aldeia_permanente", "ceramica"],
     "bioma": {"montanha": 0.18}},
    {"id": "escrita", "nome": "escrita", "ano_min": -3300, "req": ["aldeia_permanente", "arte_rupestre"]},
    {"id": "moeda", "nome": "moeda", "ano_min": -800, "req": ["escrita"]},
    {"id": "ferro", "nome": "ferro", "ano_min": -1300, "req": ["bronze"],
     "bioma": {"montanha": 0.14}},
    {"id": "engenharia", "nome": "engenharia", "ano_min": -600, "req": ["roda", "escrita"]},
    {"id": "imprensa", "nome": "imprensa", "ano_min": 1400, "req": ["escrita", "engenharia"]},
    {"id": "maquinas", "nome": "máquinas", "ano_min": 1750, "req": ["ferro", "engenharia"]},
    {"id": "eletricidade", "nome": "eletricidade", "ano_min": 1870, "req": ["maquinas"]},
    {"id": "computacao", "nome": "computação", "ano_min": 1930, "req": ["eletricidade"]},
]
TECH_BY_ID = {t["id"]: t for t in TECHS}

ECONOMY_EFFECTS = {
    "escambo": {"riqueza": 0.0, "desigualdade": -0.4, "conhecimento": 0.0,
                "felicidade": 0.0},
    "mercado_livre": {"riqueza": 1.6, "desigualdade": 1.1, "conhecimento": 0.8,
                      "felicidade": 0.2},
    "planificada": {"riqueza": 0.2, "desigualdade": -1.2, "conhecimento": -0.2,
                    "felicidade": 0.1},
    "cooperativa": {"riqueza": 0.7, "desigualdade": -0.8, "conhecimento": 0.3,
                    "felicidade": 0.7},
    "feudal": {"riqueza": 0.4, "desigualdade": 1.5, "conhecimento": -0.3,
               "felicidade": -0.5},
}

NAME_PARTS = {
    "rio": (["A", "I", "Te", "Na", "Lu"], ["ra", "mi", "na", "to", "la"]),
    "costa": (["Ma", "Se", "Ka", "O", "Vi"], ["re", "la", "no", "ta", "ri"]),
    "floresta": (["Ya", "I", "Ku", "Ta", "Me"], ["ra", "xi", "na", "ku", "ta"]),
    "montanha": (["Ka", "Du", "Tor", "Bra", "Gu"], ["rok", "dan", "mir", "tak", "ron"]),
    "planicie": (["Sa", "Ta", "Ro", "Ka", "Nu"], ["ra", "kan", "to", "mi", "ra"]),
    "ilha": (["Mo", "A", "Ke", "Ta", "Hi"], ["na", "ki", "ro", "ma", "ta"]),
}


def make_name(rng: random.Random, biome: str) -> str:
    starts, ends = NAME_PARTS.get(biome, NAME_PARTS["rio"])
    return rng.choice(starts) + rng.choice(ends)


def initial_group(gid, nome, bioma, regiao, x, y, cor, populacao, capacidade,
                  tracos, recursos, cultura, personagens, tecnologias):
    return {
        "id": gid,
        "nome": nome,
        "bioma": bioma,
        "regiao": regiao,
        "x": x,
        "y": y,
        "cor": cor,
        "populacao": populacao,
        "capacidade_base": capacidade,
        "comida": 62.0,
        "estoque_comida": 40.0,
        "saude": 66.0,
        "felicidade": 64.0,
        "coesao": 70.0,
        "riqueza": 8.0,
        "desigualdade": 18.0,
        "conhecimento": 10.0,
        "clima": {"temperatura": 0.0, "chuva": 0.0},
        "tracos": tracos,
        "recursos": recursos,
        "cultura": cultura,
        "tecnologias": tecnologias,
        "personagens": personagens,
        "estagio": "bando",
        "pais": None,
        "governo": "chefia do bando",
        "sistema_economico": "escambo",
        "extinto": False,
    }


def person(nome, papel, traco, idade):
    return {"nome": nome, "papel": papel, "traco": traco, "idade": idade}


INITIAL_STATE = {
    "planeta": "Argênia",
    "descricao": "Um planeta fictício vivo: os habitantes se desenvolvem "
                 "sozinhos e o Capitão pode alterar o que quiser.",
    "ano": -12000,
    "ciclo": 0,
    "semente": 230717,
    "contatos": [],
    "intervencoes_aplicadas": [],
    "ultimos_eventos": [
        "Seis povos despertam na era da pedra, separados por rios, "
        "florestas, montanhas e mar. Nenhum deles sabe que os outros existem."
    ],
    "manchete": "Seis povos despertam na era da pedra",
    "grupos": [
        initial_group(
            "rio", "Povo do Rio", "rio", "margens do grande rio", 390, 300,
            "#2e86ab", 140, 900,
            {"cooperacao": 78, "agressividade": 32, "curiosidade": 62,
             "adaptabilidade": 70},
            ["água", "peixes", "terra fértil", "argila"],
            ["partilha da pesca", "respeito aos anciãos"],
            [person("Ara", "líder", "justa e paciente", 41),
             person("Temu", "pescador", "observador", 27),
             person("Ila", "curandeira", "curiosa", 35)],
            ["linguagem", "fogo", "ferramentas_pedra"],
        ),
        initial_group(
            "costa", "Povo da Costa", "costa", "litoral ocidental", 205, 375,
            "#f2b134", 120, 750,
            {"cooperacao": 64, "agressividade": 45, "curiosidade": 82,
             "adaptabilidade": 78},
            ["peixes", "sal", "conchas", "madeira"],
            ["coragem no mar", "hospitalidade com viajantes"],
            [person("Mare", "líder", "ousada", 33),
             person("Kano", "construtor de jangadas", "inventivo", 29),
             person("Sela", "mergulhadora", "destemida", 24)],
            ["linguagem", "fogo", "ferramentas_pedra"],
        ),
        initial_group(
            "floresta", "Povo da Floresta", "floresta", "floresta profunda",
            535, 185, "#3a7d44", 110, 700,
            {"cooperacao": 70, "agressividade": 38, "curiosidade": 58,
             "adaptabilidade": 64},
            ["caça", "ervas medicinais", "madeira", "frutas"],
            ["silêncio na mata", "memória das plantas"],
            [person("Yara", "líder", "cautelosa", 44),
             person("Kuxi", "caçador", "silencioso", 26),
             person("Mena", "conhecedora de ervas", "sábia", 52)],
            ["linguagem", "fogo", "ferramentas_pedra"],
        ),
        initial_group(
            "montanha", "Povo da Montanha", "montanha", "cordilheira oriental",
            725, 255, "#8d6e63", 95, 550,
            {"cooperacao": 58, "agressividade": 62, "curiosidade": 50,
             "adaptabilidade": 72},
            ["pedra dura", "minérios escondidos", "cabras selvagens"],
            ["honra dos clãs", "resistência ao frio"],
            [person("Karok", "líder", "teimoso e leal", 39),
             person("Duna", "talhadora de pedra", "perfeccionista", 31),
             person("Bram", "pastor", "protetor", 28)],
            ["linguagem", "fogo", "ferramentas_pedra"],
        ),
        initial_group(
            "planicie", "Povo da Planície", "planicie", "planícies do sul",
            465, 465, "#c1666b", 150, 850,
            {"cooperacao": 55, "agressividade": 68, "curiosidade": 66,
             "adaptabilidade": 80},
            ["caça grande", "pastagens", "animais selvagens"],
            ["liberdade de movimento", "provas de coragem"],
            [person("Saran", "líder", "carismático", 36),
             person("Toma", "caçadora", "rápida e orgulhosa", 25),
             person("Nura", "rastreadora", "paciente", 30)],
            ["linguagem", "fogo", "ferramentas_pedra"],
        ),
        initial_group(
            "ilha", "Povo da Ilha", "ilha", "ilha solitária do sudeste",
            825, 495, "#7b5ea7", 80, 450,
            {"cooperacao": 82, "agressividade": 25, "curiosidade": 74,
             "adaptabilidade": 60},
            ["peixes", "frutas", "pedra vulcânica"],
            ["união da aldeia", "histórias das estrelas"],
            [person("Mona", "líder", "serena", 47),
             person("Aki", "pescador", "sonhador", 23),
             person("Hina", "contadora de histórias", "imaginativa", 38)],
            ["linguagem", "fogo", "ferramentas_pedra"],
        ),
    ],
}


def load_json(path: Path, default):
    if not path.exists():
        return deepcopy(default)
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def capacity(group: dict) -> float:
    tech = set(group["tecnologias"])
    mult = 1.0
    if "agricultura" in tech:
        mult *= 3.0
    if "domesticacao" in tech:
        mult *= 1.5
    if "aldeia_permanente" in tech:
        mult *= 1.4
    if "navegacao" in tech:
        mult *= 1.2
    if "bronze" in tech:
        mult *= 1.2
    if "ferro" in tech:
        mult *= 1.3
    if "maquinas" in tech:
        mult *= 2.0
    if "eletricidade" in tech:
        mult *= 1.6
    return group["capacidade_base"] * mult


def stage_of(group: dict) -> str:
    tech = set(group["tecnologias"])
    pop = group["populacao"]
    if group.get("pais"):
        return "país"
    if pop >= 4000 and "aldeia_permanente" in tech and (
            "escrita" in tech or "moeda" in tech):
        return "reino emergente"
    if pop >= 1500 and "aldeia_permanente" in tech:
        return "cidade"
    if pop >= 500 and "aldeia_permanente" in tech:
        return "vila"
    if "aldeia_permanente" in tech:
        return "aldeia"
    if pop >= 250:
        return "tribo"
    return "bando"


def leader(group: dict) -> dict:
    return group["personagens"][0]


def refresh_people(group: dict, rng: random.Random, years: int) -> None:
    """Gerações passam: novos nomes assumem os papéis do grupo."""
    if years < 30:
        for p in group["personagens"]:
            p["idade"] += years
        group["personagens"] = [p for p in group["personagens"]
                                if p["idade"] < 85]
        while len(group["personagens"]) < 3:
            group["personagens"].append(person(
                make_name(rng, group["bioma"]),
                rng.choice(["artesão", "agricultora", "comerciante",
                            "curandeiro", "exploradora", "guardião"]),
                rng.choice(["ambicioso", "generosa", "teimoso", "curiosa",
                            "cauteloso", "ousada"]),
                rng.randint(18, 40)))
        return
    roles = ["líder", rng.choice(["caçadora", "artesão", "agricultor",
                                  "comerciante", "curandeira", "explorador"]),
             rng.choice(["contadora de histórias", "rastreador", "ferreiro",
                         "navegadora", "sábio", "guardiã"])]
    traits = ["justo", "ambiciosa", "cauteloso", "ousada", "curioso",
              "teimosa", "generoso", "impulsiva", "paciente", "orgulhoso"]
    group["personagens"] = [
        person(make_name(rng, group["bioma"]), role, rng.choice(traits),
               rng.randint(24, 58))
        for role in roles
    ]


def apply_intervention(state: dict, intervention: dict,
                       rng: random.Random, events: list[str]) -> None:
    tipo = str(intervention.get("tipo", "livre")).lower()
    alvo = str(intervention.get("alvo", "todos")).lower()
    intensidade = clamp(float(intervention.get("intensidade", 5)), 1, 10)
    descricao = intervention.get("descricao", "")
    targets = [g for g in state["grupos"] if not g["extinto"] and (
        alvo in ("todos", "planeta", "global") or alvo in g["id"]
        or alvo in g["nome"].lower())]
    if not targets:
        targets = [g for g in state["grupos"] if not g["extinto"]]

    for g in targets:
        k = intensidade
        if tipo in ("seca", "estiagem"):
            g["clima"]["chuva"] -= k * 1.4
            g["comida"] -= k * 3.2
            g["estoque_comida"] -= k * 2.0
        elif tipo in ("enchente", "inundacao", "inundação"):
            g["clima"]["chuva"] += k * 1.4
            g["comida"] -= k * 2.4
            g["saude"] -= k * 1.8
            g["populacao"] *= 1 - k * 0.006
        elif tipo in ("terremoto", "erupcao", "erupção", "vulcao", "vulcão"):
            g["populacao"] *= 1 - k * 0.012
            g["comida"] -= k * 2.0
            g["coesao"] += k * 0.8
            if tipo in ("erupcao", "erupção", "vulcao", "vulcão"):
                g["conhecimento"] += k * 0.4
        elif tipo in ("inverno_rigoroso", "inverno", "onda_de_frio"):
            g["clima"]["temperatura"] -= k * 1.2
            g["comida"] -= k * 2.8
            g["saude"] -= k * 1.5
        elif tipo in ("doenca", "doença", "epidemia", "pandemia"):
            g["saude"] -= k * 4.0
            g["populacao"] *= 1 - k * 0.010
            g["felicidade"] -= k * 2.0
        elif tipo in ("chuva_abundante", "chuva", "bencao", "bênção"):
            g["clima"]["chuva"] += k
            g["comida"] += k * 3.0
            g["felicidade"] += k
        elif tipo in ("colheita_abundante", "colheita", "fartura"):
            g["comida"] += k * 4.0
            g["estoque_comida"] += k * 3.0
            g["felicidade"] += k * 1.2
        elif tipo in ("descoberta_recurso", "recurso", "ouro", "minerio",
                      "minério"):
            g["riqueza"] += k * 2.5
            g["conhecimento"] += k * 0.5
            recurso = descricao or "um recurso valioso"
            if recurso not in g["recursos"]:
                g["recursos"].append(recurso)
        elif tipo in ("migracao_forcada", "migração", "exodo", "êxodo"):
            g["populacao"] *= 1 - k * 0.01
            g["coesao"] -= k
            g["tracos"]["adaptabilidade"] = clamp(
                g["tracos"]["adaptabilidade"] + k)
            g["x"] = clamp(g["x"] + rng.uniform(-45, 45), 70, 930)
            g["y"] = clamp(g["y"] + rng.uniform(-35, 35), 70, 550)
        elif tipo in ("tecnologia", "conhecimento", "descoberta"):
            g["conhecimento"] += k * 3.0
        elif tipo in ("sistema_economico", "economia"):
            sistema = str(intervention.get("valor", "mercado_livre")).lower()
            g["sistema_economico"] = sistema
            g["coesao"] -= k * 0.7
            g["felicidade"] -= k * 0.5
        elif tipo in ("governo", "regime"):
            g["governo"] = str(intervention.get("valor", "novo governo"))
            g["coesao"] -= k * 0.8
        elif tipo in ("guerra",):
            g["populacao"] *= 1 - k * 0.015
            g["comida"] -= k * 2.5
            g["tracos"]["agressividade"] = clamp(
                g["tracos"]["agressividade"] + k)
        elif tipo in ("paz",):
            g["coesao"] += k * 1.5
            g["felicidade"] += k * 1.2
            g["tracos"]["agressividade"] = clamp(
                g["tracos"]["agressividade"] - k)
        else:  # intervenção livre: muda a condição, o povo reage livremente
            # Ninguém escolhe se o efeito é positivo ou negativo. O rumo
            # emerge dos traços, da coesão e das escolhas de cada povo.
            tracos = g["tracos"]
            choque = k * rng.uniform(0.6, 1.4)
            g["comida"] += (tracos["adaptabilidade"] / 100 - 0.5) * choque * 2.4
            g["felicidade"] += (g["coesao"] - 60) / 100 * choque * 1.6
            g["coesao"] += (tracos["cooperacao"] / 100 - 0.55) * choque * 1.8
            g["conhecimento"] += tracos["curiosidade"] / 100 * choque * 0.9
            g["desigualdade"] += (tracos["agressividade"] - 50) / 100 * choque
        for campo in ("comida", "estoque_comida", "saude", "felicidade",
                      "coesao", "riqueza", "desigualdade", "conhecimento"):
            g[campo] = clamp(g[campo])
        g["populacao"] = max(0.0, g["populacao"])

    nomes = ", ".join(g["nome"] for g in targets)
    texto = descricao or tipo.replace("_", " ")
    events.append(f"⚡ Intervenção do Capitão: {texto} — atingiu {nomes}. "
                  "Os habitantes terão de se virar.")
    state["intervencoes_aplicadas"].append({
        "ciclo": state["ciclo"] + 1, "tipo": tipo, "alvo": alvo,
        "intensidade": intensidade, "descricao": descricao,
    })


def leader_decision(group: dict, rng: random.Random,
                    events: list[str]) -> None:
    tracos = group["tracos"]
    chefe = leader(group)
    opcoes = []
    opcoes.append(("partilhar", tracos["cooperacao"]))
    opcoes.append(("explorar", tracos["curiosidade"]))
    opcoes.append(("expandir", tracos["agressividade"]))
    opcoes.append(("guardar", 100 - tracos["cooperacao"] * 0.6))
    opcoes.append(("ritual", group["coesao"] * 0.8))
    total = sum(peso for _, peso in opcoes)
    sorteio = rng.uniform(0, total)
    escolha = "partilhar"
    for nome, peso in opcoes:
        sorteio -= peso
        if sorteio <= 0:
            escolha = nome
            break

    if escolha == "partilhar":
        group["coesao"] += 3
        group["felicidade"] += 2
        group["estoque_comida"] -= 4
        events.append(f"{chefe['nome']}, do {group['nome']}, ordenou a "
                      "partilha das reservas. Ninguém passou fome sozinho, "
                      "e a confiança no grupo cresceu.")
    elif escolha == "explorar":
        group["conhecimento"] += 4
        events.append(f"{chefe['nome']} enviou exploradores do "
                      f"{group['nome']} para além do território conhecido. "
                      "Voltaram com histórias, mapas mentais e perguntas novas.")
    elif escolha == "expandir":
        group["populacao"] *= 0.995
        group["comida"] += 3
        group["coesao"] += 1
        events.append(f"O {group['nome']}, liderado por {chefe['nome']}, "
                      "expandiu seu território de caça e coleta. Houve "
                      "disputas nas fronteiras, mas também mais comida.")
    elif escolha == "guardar":
        group["estoque_comida"] += 8
        group["felicidade"] -= 2
        group["desigualdade"] += 2
        events.append(f"{chefe['nome']} mandou guardar as reservas do "
                      f"{group['nome']} para os tempos difíceis. Alguns "
                      "chamaram de prudência; outros, de egoísmo.")
    else:
        group["coesao"] += 4
        group["felicidade"] += 2
        events.append(f"O {group['nome']} celebrou um grande ritual conduzido "
                      f"por {chefe['nome']}. A história comum do povo ficou "
                      "mais forte.")


def discover_tech(group: dict, rng: random.Random,
                  events: list[str], diffusion: set[str], year: int) -> None:
    known = set(group["tecnologias"])
    discovered = 0
    for tech in TECHS:
        if discovered >= 1:
            break
        if tech["id"] in known:
            continue
        if not set(tech["req"]).issubset(known):
            continue
        if year < tech.get("ano_min", -99999):
            continue
        chance = 0.012
        chance += group["tracos"]["curiosidade"] / 100 * 0.045
        chance += clamp(group["conhecimento"], 0, 100) / 100 * 0.045
        chance += min(group["populacao"] / 20000, 0.03)
        chance += tech.get("bioma", {}).get(group["bioma"], 0)
        if tech["id"] in diffusion:
            chance += 0.09
        if group["comida"] < 35:
            chance *= 0.55
        if rng.random() < chance:
            group["tecnologias"].append(tech["id"])
            known.add(tech["id"])
            discovered += 1
            inventor = rng.choice(group["personagens"])
            events.append(f"💡 O {group['nome']} desenvolveu "
                          f"{tech['nome']}. {inventor['nome']} "
                          f"({inventor['papel']}) virou nome lembrado nas "
                          "histórias do povo.")


def natural_event(group: dict, rng: random.Random,
                  events: list[str]) -> None:
    if rng.random() > 0.16:
        return
    tipo = rng.choice(["seca", "enchente", "doenca", "fartura", "frio",
                       "incendio"])
    if tipo == "seca":
        group["comida"] -= rng.uniform(8, 18)
        events.append(f"Uma seca castigou o {group['nome']}. "
                      "As reservas foram racionadas e os mais velhos "
                      "lembraram tempos piores.")
    elif tipo == "enchente":
        group["comida"] -= rng.uniform(5, 14)
        group["saude"] -= rng.uniform(3, 9)
        events.append(f"Cheias atingiram o território do {group['nome']}, "
                      "destruindo abrigos e estoques.")
    elif tipo == "doenca":
        perda = rng.uniform(0.02, 0.07)
        group["populacao"] *= 1 - perda
        group["saude"] -= rng.uniform(8, 18)
        events.append(f"Uma doença se espalhou pelo {group['nome']}. "
                      "Os curandeiros fizeram o que puderam.")
    elif tipo == "fartura":
        group["comida"] += rng.uniform(10, 22)
        group["felicidade"] += 5
        events.append(f"Tempos de fartura para o {group['nome']}: caça, "
                      "pesca e coleta renderam como há gerações não se via.")
    elif tipo == "frio":
        group["comida"] -= rng.uniform(6, 14)
        group["saude"] -= rng.uniform(3, 8)
        events.append(f"Invernos rigorosos testaram o {group['nome']}. "
                      "Só os grupos mais unidos atravessaram bem.")
    else:
        group["comida"] -= rng.uniform(6, 15)
        group["conhecimento"] += 2
        events.append(f"Um incêndio varreu parte do território do "
                      f"{group['nome']}. Da cinza, aprenderam sobre o fogo "
                      "e sobre recomeçar.")


def contacts_and_relations(state: dict, rng: random.Random,
                           events: list[str]) -> dict[str, set[str]]:
    diffusion: dict[str, set[str]] = {g["id"]: set() for g in state["grupos"]}
    groups = [g for g in state["grupos"] if not g["extinto"]]
    for i, a in enumerate(groups):
        for b in groups[i + 1:]:
            distancia = math.hypot(a["x"] - b["x"], a["y"] - b["y"])
            chave = ":".join(sorted([a["id"], b["id"]]))
            alcance = 165 + min(max(a["populacao"], b["populacao"]) / 40, 90)
            if "navegacao" in a["tecnologias"] or \
                    "navegacao" in b["tecnologias"]:
                alcance += 190
            if distancia > alcance:
                continue
            if chave not in state["contatos"]:
                if rng.random() < 0.45:
                    state["contatos"].append(chave)
                    events.append(
                        f"🌍 Primeiro contato: o {a['nome']} e o {b['nome']} "
                        "descobriram que não estavam sozinhos no mundo.")
                else:
                    continue
            # difusão tecnológica entre vizinhos em contato
            diffusion[a["id"]].update(b["tecnologias"])
            diffusion[b["id"]].update(a["tecnologias"])
            agressao = (a["tracos"]["agressividade"] +
                        b["tracos"]["agressividade"]) / 2
            cooperacao = (a["tracos"]["cooperacao"] +
                          b["tracos"]["cooperacao"]) / 2
            sorteio = rng.random()
            if sorteio < agressao / 100 * 0.30:
                for g in (a, b):
                    g["populacao"] *= rng.uniform(0.97, 0.995)
                    g["comida"] -= rng.uniform(2, 7)
                events.append(f"⚔️ Conflito entre o {a['nome']} e o "
                              f"{b['nome']} por território e recursos. "
                              "Os dois lados perderam gente e comida.")
            elif sorteio < agressao / 100 * 0.30 + cooperacao / 100 * 0.45:
                for g in (a, b):
                    g["comida"] += rng.uniform(2, 6)
                    g["riqueza"] += rng.uniform(1, 4)
                    g["conhecimento"] += rng.uniform(1, 3)
                events.append(f"🤝 Comércio entre o {a['nome']} e o "
                              f"{b['nome']}: trocaram comida, ferramentas "
                              "e ideias.")
    return diffusion


def maybe_split(state: dict, group: dict, rng: random.Random,
                events: list[str]) -> None:
    if len(state["grupos"]) >= 12:
        return
    if group["populacao"] < 6500 or rng.random() > 0.12:
        return
    novo = deepcopy(group)
    novo["id"] = group["id"] + "_" + str(state["ciclo"])
    novo["nome"] = "Povo de " + make_name(rng, group["bioma"])
    novo["populacao"] = group["populacao"] * 0.22
    group["populacao"] *= 0.78
    novo["x"] = clamp(group["x"] + rng.uniform(-90, 90), 70, 930)
    novo["y"] = clamp(group["y"] + rng.uniform(-70, 70), 70, 550)
    novo["pais"] = None
    for traco in novo["tracos"]:
        novo["tracos"][traco] = clamp(
            novo["tracos"][traco] + rng.uniform(-12, 12))
    refresh_people(novo, rng, 100)
    state["grupos"].append(novo)
    events.append(f"🧭 Um grupo se separou do {group['nome']} e fundou o "
                  f"{novo['nome']}, levando consigo a língua, as técnicas "
                  "e as mágoas antigas.")


def maybe_found_country(group: dict, rng: random.Random,
                        events: list[str]) -> None:
    if group.get("pais") or stage_of(group) != "reino emergente":
        return
    if group["nome"].startswith("Povo do "):
        group["pais"] = "Reino do " + group["nome"][len("Povo do "):]
    elif group["nome"].startswith("Povo da "):
        group["pais"] = "Reino da " + group["nome"][len("Povo da "):]
    else:
        group["pais"] = "Reino de " + group["nome"].replace("Povo de ", "")
    if group["tracos"]["cooperacao"] > 68:
        group["governo"] = "conselho de anciãos"
    elif group["tracos"]["agressividade"] > 62:
        group["governo"] = "monarquia guerreira"
    else:
        group["governo"] = "monarquia"
    if group["sistema_economico"] == "escambo" and \
            "moeda" in group["tecnologias"]:
        group["sistema_economico"] = "mercado_livre"
    events.append(f"👑 Nasceu um país: o {group['nome']} se organizou como "
                  f"{group['pais']}, governado por {group['governo']}.")


def simulate_cycle(state: dict, interventions: list[dict]) -> list[str]:
    rng = random.Random(state["semente"] + state["ciclo"] * 7919)
    years = step_years(state["ano"])
    events: list[str] = []

    for intervention in interventions:
        apply_intervention(state, intervention, rng, events)

    diffusion = contacts_and_relations(state, rng, events)

    for group in list(state["grupos"]):
        if group["extinto"]:
            continue
        # clima deriva devagar de volta ao normal
        group["clima"]["chuva"] *= 0.72
        group["clima"]["temperatura"] *= 0.72
        group["clima"]["chuva"] += rng.uniform(-1.5, 1.5)
        group["clima"]["temperatura"] += rng.uniform(-1.2, 1.2)

        refresh_people(group, rng, years)
        leader_decision(group, rng, events)
        natural_event(group, rng, events)

        # produção de comida
        tech = set(group["tecnologias"])
        producao = 52
        producao += group["clima"]["chuva"] * 1.6
        producao -= abs(group["clima"]["temperatura"]) * 1.1
        if "agricultura" in tech:
            producao += 16
        if "domesticacao" in tech:
            producao += 10
        if "arco_e_flecha" in tech:
            producao += 5
        if "navegacao" in tech and group["bioma"] in ("costa", "ilha"):
            producao += 7
        producao += rng.uniform(-9, 9)
        pressao = group["populacao"] / max(capacity(group), 1)
        group["comida"] = clamp(group["comida"] * 0.45 + producao * 0.55
                                - pressao * 16)
        group["estoque_comida"] = clamp(
            group["estoque_comida"] + (group["comida"] - 55) * 0.25)

        # economia e sociedade
        efeito = ECONOMY_EFFECTS.get(group["sistema_economico"],
                                     ECONOMY_EFFECTS["escambo"])
        group["riqueza"] = clamp(group["riqueza"] + efeito["riqueza"]
                                 + (2 if "moeda" in tech else 0)
                                 + rng.uniform(-1, 1))
        group["desigualdade"] = clamp(group["desigualdade"]
                                      + efeito["desigualdade"]
                                      + rng.uniform(-1, 1))
        group["conhecimento"] = clamp(
            group["conhecimento"] + efeito["conhecimento"]
            + group["tracos"]["curiosidade"] / 100 * 0.55
            + (0.8 if "escrita" in tech else 0) + rng.uniform(-0.3, 0.6))

        # saúde e felicidade perseguem as condições de vida
        alvo_saude = 45 + group["comida"] * 0.45
        group["saude"] = clamp(group["saude"] +
                               (alvo_saude - group["saude"]) * 0.35
                               + rng.uniform(-3, 3))
        alvo_felicidade = (group["comida"] * 0.35 + group["saude"] * 0.25
                           + group["coesao"] * 0.30
                           - group["desigualdade"] * 0.18 + 12)
        group["felicidade"] = clamp(
            group["felicidade"] + (alvo_felicidade - group["felicidade"]) * 0.4
            + efeito["felicidade"] + rng.uniform(-2, 2))
        group["coesao"] = clamp(group["coesao"] + rng.uniform(-2.5, 2.5)
                                + (2 if group["comida"] < 35 else 0))

        # população: cresce com comida e saúde, sofre com escassez
        crescimento = (group["comida"] - 52) / 100 * 0.55
        crescimento += (group["saude"] - 60) / 100 * 0.30
        crescimento -= max(0.0, pressao - 0.85) * 0.55
        crescimento = clamp(crescimento, -0.30, 0.17)
        # ciclos longos comportam mais crescimento acumulado
        fator = crescimento * min(years / 200, 1.6)
        group["populacao"] = max(0.0, group["populacao"] * (1 + fator))

        discover_tech(group, rng, events, diffusion.get(group["id"], set()), state["ano"])
        maybe_split(state, group, rng, events)
        maybe_found_country(group, rng, events)
        group["estagio"] = stage_of(group)

        if group["populacao"] < 15:
            group["extinto"] = True
            group["populacao"] = 0
            events.append(f"🕯️ O {group['nome']} desapareceu. Restaram "
                          "ferramentas, histórias nos povos vizinhos e "
                          "silêncio onde havia um povo.")

    state["ano"] += years
    state["ciclo"] += 1
    state["ultimos_eventos"] = events[-14:]
    importantes = [e for e in events if e[:1] in "⚡💡🌍👑🕯️"]
    state["manchete"] = (importantes[-1].split(". ")[0] if importantes
                         else f"A vida segue em Argênia, ano "
                              f"{fmt_year(state['ano'])}")
    return events


def render_map(state: dict) -> str:
    markers = []
    for g in state["grupos"]:
        if g["extinto"]:
            continue
        raio = 16 + min(math.sqrt(max(g["populacao"], 1)) / 2.2, 46)
        markers.append(
            f'<circle cx="{g["x"]}" cy="{g["y"]}" r="{raio:.0f}" '
            f'fill="{g["cor"]}" fill-opacity="0.35" stroke="{g["cor"]}" '
            f'stroke-width="2"/>'
            f'<circle cx="{g["x"]}" cy="{g["y"]}" r="5" fill="{g["cor"]}"/>'
            f'<text x="{g["x"]}" y="{g["y"] - raio - 8:.0f}" '
            f'text-anchor="middle" font-size="17" font-weight="bold" '
            f'fill="#173042">{g["pais"] or g["nome"]}</text>'
            f'<text x="{g["x"]}" y="{g["y"] + raio + 20:.0f}" '
            f'text-anchor="middle" font-size="14" fill="#33566b">'
            f'{fmt_num(g["populacao"])} habitantes</text>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 620" role="img" aria-label="Mapa de Argênia">
  <defs>
    <linearGradient id="mar" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#bfe3f2"/>
      <stop offset="1" stop-color="#7fb8d8"/>
    </linearGradient>
  </defs>
  <rect width="1000" height="620" fill="url(#mar)"/>
  <path d="M90,300 C120,170 300,90 470,120 C620,145 660,250 610,360 C560,470 430,560 300,545 C170,530 65,430 90,300 Z" fill="#e8dcc0" stroke="#c9b98f" stroke-width="3"/>
  <path d="M640,180 C720,110 880,130 915,240 C945,335 870,455 760,460 C665,465 590,390 600,300 C606,245 615,210 640,180 Z" fill="#e3d3ae" stroke="#c9b98f" stroke-width="3"/>
  <path d="M760,500 C800,465 885,470 905,515 C920,552 870,588 812,582 C762,577 730,535 760,500 Z" fill="#e8dcc0" stroke="#c9b98f" stroke-width="3"/>
  <text x="500" y="52" text-anchor="middle" font-size="34" font-weight="bold" fill="#173042">Argênia — {fmt_year(state["ano"])}</text>
  <text x="500" y="82" text-anchor="middle" font-size="17" fill="#33566b">{era_for_year(state["ano"])} · ciclo {state["ciclo"]}</text>
  {''.join(markers)}
</svg>
'''


def render_readme(state: dict) -> str:
    linhas = []
    for g in state["grupos"]:
        if g["extinto"]:
            linhas.append(f"| {g['nome']} | {g['regiao']} | extinto | — | — "
                          "| — | — | — |")
            continue
        techs = ", ".join(TECH_BY_ID[t]["nome"]
                          for t in g["tecnologias"][-3:])
        linhas.append(
            f"| **{g['pais'] or g['nome']}** | {g['regiao']} | "
            f"{fmt_num(g['populacao'])} | {g['comida']:.0f} | "
            f"{g['saude']:.0f} | {g['felicidade']:.0f} | {techs} | "
            f"{g['estagio']} |")
    povos = []
    for g in state["grupos"]:
        if g["extinto"]:
            continue
        pessoas = "; ".join(
            f"**{p['nome']}** ({p['papel']}, {p['traco']})"
            for p in g["personagens"])
        povos.append(
            f"### {g['pais'] or g['nome']}\n"
            f"- **Território:** {g['regiao']} · **Estágio:** {g['estagio']} · "
            f"**Governo:** {g['governo']} · **Economia:** "
            f"{g['sistema_economico'].replace('_', ' ')}\n"
            f"- **Recursos:** {', '.join(g['recursos'])}\n"
            f"- **Cultura:** {', '.join(g['cultura'])}\n"
            f"- **Pessoas em destaque:** {pessoas}\n")
    eventos = "\n".join(f"- {e}" for e in state["ultimos_eventos"])
    return f"""# 🪐 Argênia — um planeta vivo

> Os habitantes se desenvolvem sozinhos. O Capitão pode alterar o que
> quiser. Eles que se virem.

![Mapa de Argênia](assets/mapa.svg)

## 📰 Jornal do planeta — {fmt_year(state['ano'])} ({era_for_year(state['ano'])})

**{state['manchete']}**

{eventos}

## 🌍 Os povos

| Povo | Território | População | Comida | Saúde | Felicidade | Tecnologias recentes | Estágio |
|---|---|---:|---:|---:|---:|---|---|
{chr(10).join(linhas)}

{chr(10).join(povos)}
## ⚡ Como intervir

O Capitão tem controle total. É só pedir para a Mugi, por exemplo:

- “Lança uma seca no Povo do Rio”
- “Faz um vulcão entrar em erupção perto da Ilha”
- “Dá uma descoberta de ouro para o Povo da Montanha”
- “Quando tiverem economia, coloca o Povo da Costa em mercado livre
  e o do Rio em economia planificada”

A ordem entra na fila de intervenções e é aplicada no próximo ciclo.
Enquanto isso, o planeta continua evoluindo sozinho, um ciclo por dia.
A história completa fica em [`history/log.md`](history/log.md).
"""


def append_history(state: dict, events: list[str]) -> None:
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not HISTORY_PATH.exists():
        HISTORY_PATH.write_text("# 📜 História de Argênia\n",
                               encoding="utf-8")
    bloco = [f"\n## {fmt_year(state['ano'])} — {era_for_year(state['ano'])} "
             f"(ciclo {state['ciclo']})\n"]
    bloco.extend(f"- {e}\n" for e in events)
    with HISTORY_PATH.open("a", encoding="utf-8") as fh:
        fh.writelines(bloco)


def render_all(state: dict) -> None:
    MAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    MAP_PATH.write_text(render_map(state), encoding="utf-8")
    README_PATH.write_text(render_readme(state), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--init", action="store_true",
                        help="cria o estado inicial se ele não existir")
    parser.add_argument("--render-only", action="store_true",
                        help="só regenera mapa e jornal")
    parser.add_argument("--cycles", type=int, default=1)
    args = parser.parse_args()

    if args.init and not STATE_PATH.exists():
        save_json(STATE_PATH, INITIAL_STATE)
        save_json(INTERVENTIONS_PATH, [])
        append_history(INITIAL_STATE, INITIAL_STATE["ultimos_eventos"])

    state = load_json(STATE_PATH, INITIAL_STATE)
    if args.render_only:
        render_all(state)
        print(f"Argênia renderizada: {fmt_year(state['ano'])}")
        return

    interventions = load_json(INTERVENTIONS_PATH, [])
    for i in range(max(1, args.cycles)):
        events = simulate_cycle(state, interventions if i == 0 else [])
        append_history(state, events)
        print(f"Ciclo {state['ciclo']}: {fmt_year(state['ano'])} — "
              f"{len(events)} eventos")
    save_json(STATE_PATH, state)
    save_json(INTERVENTIONS_PATH, [])
    render_all(state)


if __name__ == "__main__":
    main()
