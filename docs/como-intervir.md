# ⚡ Como intervir em Argênia

O Capitão tem **controle total** sobre as condições do mundo. Os habitantes
continuam se desenvolvendo sozinhos entre uma intervenção e outra — eles
reagem, se adaptam, prosperam ou quebram conforme as próprias escolhas.

## Pedindo para a Mugi

Basta dizer em linguagem natural, por exemplo:

- “Lança uma seca forte no Povo do Rio.”
- “Faz um vulcão entrar em erupção perto da Ilha.”
- “Espalha uma doença pelo Povo da Planície.”
- “Dá uma descoberta de ouro para o Povo da Montanha.”
- “Força o Povo da Floresta a migrar.”
- “Quando existirem economias, coloca a Costa em mercado livre e o Rio
  em economia planificada, e lança a mesma seca nos dois.”

A Mugi registra a ordem em `data/interventions.json`. Ela é aplicada no
início do próximo ciclo diário, e o resultado aparece no jornal do
`README.md` e no histórico em `history/log.md`.

## Formato da fila de intervenções

```json
[
  {
    "tipo": "seca",
    "alvo": "rio",
    "intensidade": 7,
    "descricao": "uma seca longa sobre o grande rio"
  }
]
```

- `alvo`: `rio`, `costa`, `floresta`, `montanha`, `planicie`, `ilha`
  ou `todos`.
- `intensidade`: de 1 (leve) a 10 (apocalíptica).
- Tipos reconhecidos: `seca`, `enchente`, `terremoto`, `erupcao`,
  `inverno_rigoroso`, `doenca`, `chuva_abundante`, `colheita_abundante`,
  `descoberta_recurso`, `migracao_forcada`, `tecnologia`,
  `sistema_economico` (com `valor`: `mercado_livre`, `planificada`,
  `cooperativa`, `feudal` ou `escambo`), `governo` (com `valor`),
  `guerra`, `paz` e `livre`.

Nenhuma intervenção pede para escolher se o efeito é positivo ou
negativo. O Capitão muda a condição e cada povo reage livremente,
conforme seus traços, sua coesão e suas escolhas. O resultado pode
surpreender para qualquer lado.

## O ritmo do tempo

Um ciclo roda por dia. Na pré-história cada ciclo avança séculos; conforme
as civilizações ficam complexas, o passo diminui até poucos anos por ciclo.
Para acelerar manualmente, use a aba **Actions → Evoluir Argênia →
Run workflow** e escolha quantos ciclos avançar.
