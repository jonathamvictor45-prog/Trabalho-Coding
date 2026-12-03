# My Nassau Academy

Repositório: https://github.com/jonathamvictor45-prog/Trabalho-Coding

Portal acadêmico de **faltas e notas**: o aluno consulta suas notas, média e faltas; o professor lança notas e registra a chamada de cada aula.

## Equipe

- Jonathan Victor
- Paulo Henrique
- Luan Rios
- Maxwell Nobre
- Clovis Pedroso
- Elysson Vitor

Disciplina: Code · Período: 2º período

## Objetivo

Substituir papel e planilhas soltas por um sistema único, com login por perfil e dados guardados em banco de dados.

## Funcionalidades

- Login de aluno (matrícula) e professor (usuário), com senha em hash
- Aluno: lista de disciplinas, notas por avaliação, média ponderada, faltas e limite permitido
- Professor: lista de turmas, lançamento de notas (0 a 10), chamada por dia de aula, busca de alunos
- Validações: nota fora de 0 a 10, data futura, dia sem aula, acesso a dados de outro usuário

## Conteúdos utilizados

Funções (`def`), `if/elif/else`, `for` e `while`, `enumerate()`, listas, tuplas, dicionários, `None`, métodos como `append()`, `get()`, `items()` e `pop()`, `print()` e `getpass()`.

## Estrutura

```
├── backend/
│   ├── app.py            # API Flask (rotas, login, validações)
│   ├── criar_banco.py    # cria o banco, as tabelas e dados de exemplo
│   ├── schema.sql        # estrutura das tabelas
│   ├── config.py         # conexão (NÃO vai pro GitHub)
│   ├── config.example.py # modelo do config.py
│   └── requirements.txt
├── *.html, *.css, *.js   # telas do site
├── brasao.svg
├── iniciar.bat           # roda tudo com dois cliques (Windows)
├── fluxograma.svg
├── slides/               # apresentação
└── prints/               # capturas de tela
```

## Como executar

1. Instale o **PostgreSQL** (anote a senha do usuário `postgres`, porta 5432) e o **Python**, marcando "Add Python to PATH".
2. O `iniciar.bat` cria o `backend/config.py` a partir do `config.example.py` (se for rodar à mão, copie você mesmo).
3. Dê dois cliques em `iniciar.bat`. Na primeira vez ele instala as dependências, pede a senha do PostgreSQL e cria o banco.
4. O site abre em http://127.0.0.1:5000

Manualmente: `cd backend`, `pip install -r requirements.txt`, `python criar_banco.py` e `python app.py`.

## Logins de teste (senha `123456`)

- Aluno: matrículas `2026001` a `2026015`
- Professor: usuários `prof1` a `prof5`

## Testes realizados

| Teste | Entrada | Resultado esperado |
|---|---|---|
| Login válido | Matrícula 2026001, senha 123456 | Abre o painel do aluno |
| Senha errada | Senha incorreta | "Matrícula/usuário ou senha incorretos." |
| Nota inválida | Nota 11 | Erro: use de 0 a 10 |
| Chamada no futuro | Data que ainda não chegou | "Essa aula ainda não aconteceu." |
| Dia sem aula | Data fora dos dias da turma | "Esse dia não é dia de aula desta turma." |
| Disciplina de outro aluno | Id não cursado | "Disciplina não encontrada." |

## Fluxograma

Veja [`fluxograma.svg`](fluxograma.svg).
