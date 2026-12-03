"""
My Nassau Academy — API em Python (Flask + PostgreSQL)

Como rodar:
    pip install -r requirements.txt
    (ajuste a senha no config.py)
    python criar_banco.py     (só na primeira vez)
    python app.py

Depois abra:  http://127.0.0.1:5000
"""
import os
import re
from datetime import date

import psycopg
from psycopg.rows import dict_row
from flask import Flask, g, jsonify, request, send_from_directory
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash

from config import DATABASE_URL

PASTA = os.path.dirname(os.path.abspath(__file__))
PASTA_SITE = os.path.dirname(PASTA)             # a pasta com os .html

app = Flask(__name__)
# Chave que assina os tokens de login. Em produção, use uma chave secreta de verdade.
CHAVE_SECRETA = os.environ.get("NASSAU_SECRET", "troque-esta-chave-em-producao")
assinador = URLSafeTimedSerializer(CHAVE_SECRETA)
VALIDADE_TOKEN = 60 * 60 * 8  # 8 horas

PESOS = {"av1": 4, "av2": 4, "trabalho": 2}


# ---------------------------------------------------------------
# Banco de dados: uma conexão por requisição
# ---------------------------------------------------------------
def db():
    if "db" not in g:
        # row_factory=dict_row: cada linha vira um dicionário -> linha["nome"]
        g.db = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    return g.db


def consulta(sql, parametros=()):
    """Roda um SELECT e devolve todas as linhas."""
    return db().execute(sql, parametros).fetchall()


def consulta_um(sql, parametros=()):
    """Roda um SELECT e devolve só a primeira linha (ou None)."""
    return db().execute(sql, parametros).fetchone()


@app.teardown_appcontext
def fechar_db(_erro):
    conexao = g.pop("db", None)
    if conexao is not None:
        conexao.close()   # sem commit() = desfaz o que ficou pela metade


# ---------------------------------------------------------------
# Autenticação: login devolve um token, as outras rotas exigem ele
# ---------------------------------------------------------------
def exige_login(perfil):
    """Decorador: só deixa passar quem tem token válido do perfil certo."""
    def decorador(funcao):
        def envolvida(*args, **kwargs):
            cabecalho = request.headers.get("Authorization", "")
            if not cabecalho.startswith("Bearer "):
                return jsonify(erro="Faça login para continuar."), 401
            try:
                dados = assinador.loads(cabecalho[7:], max_age=VALIDADE_TOKEN)
            except SignatureExpired:
                return jsonify(erro="Sessão expirada. Entre de novo."), 401
            except BadSignature:
                return jsonify(erro="Token inválido."), 401
            if dados.get("perfil") != perfil:
                return jsonify(erro="Sem permissão para isso."), 403
            g.usuario_id = dados["id"]
            return funcao(*args, **kwargs)
        envolvida.__name__ = funcao.__name__
        return envolvida
    return decorador


@app.post("/api/login")
def login():
    corpo = request.get_json(silent=True) or {}
    perfil = corpo.get("perfil")
    usuario = str(corpo.get("usuario", "")).strip()
    senha = str(corpo.get("senha", ""))

    if perfil == "aluno":
        linha = db().execute("SELECT * FROM aluno WHERE matricula = %s", (usuario,)).fetchone()
    elif perfil == "professor":
        linha = db().execute("SELECT * FROM professor WHERE usuario = %s", (usuario,)).fetchone()
    else:
        return jsonify(erro="Perfil inválido."), 400

    # mesma mensagem para "usuário não existe" e "senha errada" (não vaza qual foi)
    if linha is None or not check_password_hash(linha["senha_hash"], senha):
        return jsonify(erro="Matrícula/usuário ou senha incorretos."), 401

    token = assinador.dumps({"id": linha["id"], "perfil": perfil})
    return jsonify(token=token, nome=linha["nome"], perfil=perfil)


# ---------------------------------------------------------------
# Funções de apoio
# ---------------------------------------------------------------
def media(notas):
    """Média ponderada só com as notas lançadas (None = ainda não lançou)."""
    soma = pesos = 0
    for tipo, peso in PESOS.items():
        v = notas.get(tipo)
        if v is not None:
            soma += v * peso
            pesos += peso
    return round(soma / pesos, 2) if pesos else None


def disciplina_do_professor(disciplina_id):
    """Garante que a disciplina pertence ao professor logado."""
    return db().execute(
        "SELECT * FROM disciplina WHERE id = %s AND professor_id = %s",
        (disciplina_id, g.usuario_id),
    ).fetchone()


def faltas_do_aluno(aluno_id, disciplina_id):
    linha = db().execute(
        """SELECT m.faltas_anteriores
                + (SELECT COUNT(*) FROM frequencia f
                    WHERE f.aluno_id = m.aluno_id
                      AND f.disciplina_id = m.disciplina_id
                      AND NOT f.presente) AS total
             FROM matricula m
            WHERE m.aluno_id = %s AND m.disciplina_id = %s""",
        (aluno_id, disciplina_id),
    ).fetchone()
    return linha["total"] if linha else 0


def notas_do_aluno(aluno_id, disciplina_id):
    linhas = db().execute(
        "SELECT tipo, valor::float AS valor FROM nota WHERE aluno_id = %s AND disciplina_id = %s",
        (aluno_id, disciplina_id),
    ).fetchall()
    notas = {"av1": None, "av2": None, "trabalho": None}
    for l in linhas:
        notas[l["tipo"]] = l["valor"]
    return notas


# ---------------------------------------------------------------
# PROFESSOR
# ---------------------------------------------------------------
@app.get("/api/professor/turmas")
@exige_login("professor")
def turmas_do_professor():
    linhas = db().execute(
        """SELECT d.id, d.nome, d.limite_faltas, d.dias_semana,
                  (SELECT COUNT(*) FROM matricula m WHERE m.disciplina_id = d.id) AS qtd_alunos
             FROM disciplina d WHERE d.professor_id = %s ORDER BY d.id""",
        (g.usuario_id,),
    ).fetchall()
    return jsonify([
        {
            "id": l["id"], "nome": l["nome"], "limiteFaltas": l["limite_faltas"],
            "diasDeAula": l["dias_semana"],
            "qtdAlunos": l["qtd_alunos"],
        }
        for l in linhas
    ])


@app.get("/api/professor/turmas/<int:disciplina_id>/alunos")
@exige_login("professor")
def alunos_da_turma(disciplina_id):
    d = disciplina_do_professor(disciplina_id)
    if d is None:
        return jsonify(erro="Turma não encontrada."), 404

    alunos = db().execute(
        """SELECT a.id, a.matricula, a.nome FROM aluno a
             JOIN matricula m ON m.aluno_id = a.id
            WHERE m.disciplina_id = %s ORDER BY a.nome""",
        (disciplina_id,),
    ).fetchall()

    resposta = []
    for a in alunos:
        notas = notas_do_aluno(a["id"], disciplina_id)
        resposta.append({
            "matricula": a["matricula"], "nome": a["nome"],
            "notas": notas, "media": media(notas),
            "faltas": faltas_do_aluno(a["id"], disciplina_id),
        })
    return jsonify({
        "turma": {"id": d["id"], "nome": d["nome"], "limiteFaltas": d["limite_faltas"],
                  "diasDeAula": d["dias_semana"]},
        "alunos": resposta,
    })


@app.put("/api/professor/turmas/<int:disciplina_id>/notas")
@exige_login("professor")
def salvar_notas(disciplina_id):
    """Corpo: { "2026001": {"av1": 8.5, "av2": null, "trabalho": 9}, ... }"""
    if disciplina_do_professor(disciplina_id) is None:
        return jsonify(erro="Turma não encontrada."), 404
    corpo = request.get_json(silent=True)
    if not isinstance(corpo, dict):
        return jsonify(erro="Formato inválido."), 400

    # valida TUDO antes de gravar qualquer coisa
    para_gravar = []
    for matricula, notas in corpo.items():
        aluno = db().execute(
            """SELECT a.id FROM aluno a JOIN matricula m ON m.aluno_id = a.id
                WHERE a.matricula = %s AND m.disciplina_id = %s""",
            (matricula, disciplina_id),
        ).fetchone()
        if aluno is None:
            return jsonify(erro=f"Aluno {matricula} não é desta turma."), 400
        for tipo, valor in (notas or {}).items():
            if tipo not in PESOS:
                return jsonify(erro=f"Avaliação '{tipo}' não existe."), 400
            if valor is not None:
                if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not 0 <= valor <= 10:
                    return jsonify(erro=f"Nota inválida para {matricula}: use de 0 a 10."), 400
                valor = round(float(valor), 1)
            para_gravar.append((aluno["id"], disciplina_id, tipo, valor))

    # ON CONFLICT ... DO UPDATE ("upsert"): se a nota já existe atualiza, senão cria
    with db().cursor() as cur:
        cur.executemany(
            """INSERT INTO nota (aluno_id, disciplina_id, tipo, valor) VALUES (%s, %s, %s, %s)
               ON CONFLICT (aluno_id, disciplina_id, tipo) DO UPDATE SET valor = EXCLUDED.valor""",
            para_gravar,
        )
    db().commit()
    return jsonify(ok=True, gravadas=len(para_gravar))


@app.get("/api/professor/turmas/<int:disciplina_id>/presenca")
@exige_login("professor")
def dias_registrados(disciplina_id):
    """Lista as datas que já têm chamada salva (para pintar o calendário)."""
    if disciplina_do_professor(disciplina_id) is None:
        return jsonify(erro="Turma não encontrada."), 404
    linhas = db().execute(
        "SELECT DISTINCT data FROM frequencia WHERE disciplina_id = %s ORDER BY data",
        (disciplina_id,),
    ).fetchall()
    return jsonify([str(l["data"]) for l in linhas])


def data_valida(texto):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", texto):
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


@app.get("/api/professor/turmas/<int:disciplina_id>/presenca/<dia>")
@exige_login("professor")
def chamada_do_dia(disciplina_id, dia):
    if disciplina_do_professor(disciplina_id) is None:
        return jsonify(erro="Turma não encontrada."), 404
    if data_valida(dia) is None:
        return jsonify(erro="Data inválida (use AAAA-MM-DD)."), 400

    alunos = db().execute(
        """SELECT a.id, a.matricula, a.nome FROM aluno a
             JOIN matricula m ON m.aluno_id = a.id
            WHERE m.disciplina_id = %s ORDER BY a.nome""",
        (disciplina_id,),
    ).fetchall()
    salvas = {
        l["aluno_id"]: l["presente"]
        for l in db().execute(
            "SELECT aluno_id, presente FROM frequencia WHERE disciplina_id = %s AND data = %s",
            (disciplina_id, dia),
        )
    }
    registrada = bool(salvas)
    return jsonify({
        "data": dia, "registrada": registrada,
        # sem chamada salva, todo mundo começa presente
        "alunos": [
            {"matricula": a["matricula"], "nome": a["nome"], "presente": salvas.get(a["id"], True)}
            for a in alunos
        ],
    })


@app.put("/api/professor/turmas/<int:disciplina_id>/presenca/<dia>")
@exige_login("professor")
def salvar_chamada(disciplina_id, dia):
    """Corpo: { "2026001": true, "2026002": false, ... }  (true = presente)"""
    d = disciplina_do_professor(disciplina_id)
    if d is None:
        return jsonify(erro="Turma não encontrada."), 404
    data = data_valida(dia)
    if data is None:
        return jsonify(erro="Data inválida (use AAAA-MM-DD)."), 400
    if data > date.today():
        return jsonify(erro="Essa aula ainda não aconteceu."), 400
    if data.isoweekday() % 7 not in d["dias_semana"]:   # 0=domingo ... 6=sábado
        return jsonify(erro="Esse dia não é dia de aula desta turma."), 400

    corpo = request.get_json(silent=True)
    if not isinstance(corpo, dict):
        return jsonify(erro="Formato inválido."), 400

    linhas = []
    for matricula, presente in corpo.items():
        aluno = db().execute(
            """SELECT a.id FROM aluno a JOIN matricula m ON m.aluno_id = a.id
                WHERE a.matricula = %s AND m.disciplina_id = %s""",
            (matricula, disciplina_id),
        ).fetchone()
        if aluno is None or not isinstance(presente, bool):
            return jsonify(erro=f"Dado inválido para {matricula}."), 400
        linhas.append((aluno["id"], disciplina_id, dia, presente))

    with db().cursor() as cur:
        cur.executemany(
            """INSERT INTO frequencia (aluno_id, disciplina_id, data, presente) VALUES (%s, %s, %s, %s)
               ON CONFLICT (aluno_id, disciplina_id, data) DO UPDATE SET presente = EXCLUDED.presente""",
            linhas,
        )
    db().commit()
    return jsonify(ok=True, gravados=len(linhas))


# ---------------------------------------------------------------
# ALUNO (só enxerga os próprios dados)
# ---------------------------------------------------------------
@app.get("/api/aluno/disciplinas")
@exige_login("aluno")
def disciplinas_do_aluno():
    linhas = db().execute(
        """SELECT d.id, d.nome, p.nome AS professor
             FROM disciplina d
             JOIN matricula m ON m.disciplina_id = d.id
             JOIN professor p ON p.id = d.professor_id
            WHERE m.aluno_id = %s ORDER BY d.id""",
        (g.usuario_id,),
    ).fetchall()
    return jsonify([dict(l) for l in linhas])


@app.get("/api/aluno/disciplinas/<int:disciplina_id>")
@exige_login("aluno")
def detalhe_da_disciplina(disciplina_id):
    d = db().execute(
        """SELECT d.*, p.nome AS professor FROM disciplina d
             JOIN matricula m ON m.disciplina_id = d.id
             JOIN professor p ON p.id = d.professor_id
            WHERE d.id = %s AND m.aluno_id = %s""",
        (disciplina_id, g.usuario_id),
    ).fetchone()
    if d is None:
        return jsonify(erro="Disciplina não encontrada."), 404

    notas = notas_do_aluno(g.usuario_id, disciplina_id)
    registros = db().execute(
        "SELECT data, presente FROM frequencia WHERE aluno_id = %s AND disciplina_id = %s ORDER BY data DESC",
        (g.usuario_id, disciplina_id),
    ).fetchall()
    return jsonify({
        "nome": d["nome"], "professor": d["professor"],
        "notas": notas, "pesos": PESOS, "media": media(notas),
        "faltas": {
            "total": faltas_do_aluno(g.usuario_id, disciplina_id),
            "limite": d["limite_faltas"], "totalAulas": d["total_aulas"],
            "registros": [{"data": str(r["data"]), "presente": r["presente"]} for r in registros],
        },
    })


# ---------------------------------------------------------------
# Entrega as páginas do site (index.html, style.css, ...)
# assim tudo roda em http://127.0.0.1:5000 e não precisa de CORS
# ---------------------------------------------------------------
EXTENSOES_PUBLICAS = {".html", ".css", ".js", ".svg"}


@app.get("/")
def inicio():
    return send_from_directory(PASTA_SITE, "index.html")


@app.get("/<path:arquivo>")
def arquivos_do_site(arquivo):
    # só entrega arquivos do site, nunca a pasta backend (onde fica o banco)
    if "/" in arquivo or os.path.splitext(arquivo)[1] not in EXTENSOES_PUBLICAS:
        return jsonify(erro="Não encontrado."), 404
    return send_from_directory(PASTA_SITE, arquivo)


if __name__ == "__main__":
    try:
        psycopg.connect(DATABASE_URL).close()
    except psycopg.OperationalError as erro:
        raise SystemExit(f"Não consegui conectar ao PostgreSQL. Confira o config.py.\nDetalhe: {erro}")
    app.run(debug=True, port=5000)
