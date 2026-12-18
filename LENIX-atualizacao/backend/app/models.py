from datetime import date, datetime, date as datetime_date
from typing import Any, Optional
from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, deferred
from .db import Base, now

S = lambda n=200, d="", **k: mapped_column(String(n), default=d, **k)
T = lambda **k: mapped_column(Text, default="", **k)
J = lambda d=list: mapped_column(JSON, default=d)
I = lambda d=0, **k: mapped_column(Integer, default=d, **k)
D = lambda **k: mapped_column(DateTime, nullable=True, **k)
NOW = lambda **k: mapped_column(DateTime, default=now, **k)
PK = lambda: mapped_column(Integer, primary_key=True)
FK = lambda t, null=True, **k: mapped_column(ForeignKey(t, ondelete="SET NULL" if null else "CASCADE"), nullable=null, index=True, **k)
B = lambda d=False: mapped_column(Boolean, default=d)


# ---------- acesso ----------
class Client(Base):
    __tablename__ = "clients"
    id: Mapped[int] = PK()
    name: Mapped[str] = S()
    segment: Mapped[str] = S()
    website: Mapped[str] = S(400)
    contact_name: Mapped[str] = S()
    contact_email: Mapped[str] = S()
    contact_phone: Mapped[str] = S(60)
    status: Mapped[str] = S(20, "ativo")            # pendente | ativo | pausado | encerrado
    notes: Mapped[str] = T()
    created_at: Mapped[datetime] = NOW()


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = PK()
    email: Mapped[str] = S(unique=True)
    name: Mapped[str] = S()
    password_hash: Mapped[str] = S(300)
    role: Mapped[str] = S(20, "client")             # owner | client
    client_id: Mapped[Optional[int]] = FK("clients.id")
    active: Mapped[bool] = B(True)
    created_at: Mapped[datetime] = NOW()
    last_login: Mapped[Optional[datetime]] = D()


class UserSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = FK("users.id", False)
    created_at: Mapped[datetime] = NOW()
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    ip: Mapped[str] = S(60)
    agent: Mapped[str] = S(300)


class Brand(Base):
    __tablename__ = "brands"
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), primary_key=True)
    visual: Mapped[str] = T()
    colors: Mapped[list] = J()
    tone: Mapped[str] = T()
    audience: Mapped[str] = T()
    positioning: Mapped[str] = T()
    language: Mapped[str] = T()
    values: Mapped[str] = T()
    allowed_topics: Mapped[list] = J()
    forbidden_topics: Mapped[list] = J()
    guidelines: Mapped[str] = T()
    objectives: Mapped[str] = T()
    differentials: Mapped[str] = T()
    competitors: Mapped[list] = J()
    personality: Mapped[str] = T()
    updated_at: Mapped[datetime] = NOW()


# ---------- organização ----------
class Unit(Base):
    __tablename__ = "units"
    slug: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = S()
    floor: Mapped[int] = I(1)
    kind: Mapped[str] = S(20, "departamento")       # departamento | especial | conselho
    mission: Mapped[str] = T()
    active: Mapped[bool] = B(True)
    position: Mapped[int] = I()


class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[int] = PK()
    code: Mapped[str] = S(20, unique=True)
    name: Mapped[str] = S(80)
    role: Mapped[str] = S(120)
    unit_slug: Mapped[str] = mapped_column(ForeignKey("units.slug"), index=True)
    boss_id: Mapped[Optional[int]] = FK("agents.id")
    is_director: Mapped[bool] = B()
    specialties: Mapped[list] = J()
    tools: Mapped[list] = J()
    kinds: Mapped[list] = J()                       # tipos de tarefa que executa
    goals: Mapped[list] = J()
    policy: Mapped[dict] = J(dict)                  # governança: dados, decisões, quando parar/escalar
    style: Mapped[str] = T()
    status: Mapped[str] = S(20, "livre")            # livre | trabalhando | revisando | reuniao | treinando | bloqueado
    current_task_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    active: Mapped[bool] = B(True)
    created_at: Mapped[datetime] = NOW()


class AgentSkill(Base):
    __tablename__ = "agent_skills"
    id: Mapped[int] = PK()
    agent_id: Mapped[int] = FK("agents.id", False)
    name: Mapped[str] = S()
    origin: Mapped[str] = S(20, "base")             # base | treinamento
    evidence: Mapped[str] = T()
    created_at: Mapped[datetime] = NOW()


# ---------- trabalho ----------
class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = PK()
    client_id: Mapped[Optional[int]] = FK("clients.id")
    title: Mapped[str] = S(300)
    goal: Mapped[str] = T()
    origin: Mapped[str] = S(30, "ceo")              # ceo | cliente | autonomia
    status: Mapped[str] = S(20, "ativo")            # ativo | aguardando | concluido | cancelado
    priority: Mapped[int] = I(2)                    # 1 alta, 2 normal, 3 baixa
    indicators: Mapped[list] = J()
    planned_by: Mapped[str] = S(20, "regras")       # ia | regras
    due_at: Mapped[Optional[datetime]] = D()
    final_output: Mapped[str] = T()
    created_at: Mapped[datetime] = NOW()
    completed_at: Mapped[Optional[datetime]] = D()


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = PK()
    project_id: Mapped[Optional[int]] = FK("projects.id")
    client_id: Mapped[Optional[int]] = FK("clients.id")
    title: Mapped[str] = S(300)
    brief: Mapped[str] = T()
    kind: Mapped[str] = S(40, "geral")
    params: Mapped[dict] = J(dict)
    unit_slug: Mapped[str] = S(40)
    agent_id: Mapped[Optional[int]] = FK("agents.id")
    reviewer_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = S(20, "fila", index=True)  # fila|executando|revisao|ajustes|auditoria|aprovacao|concluida|bloqueada|falhou|cancelada
    priority: Mapped[int] = I(2)
    due_at: Mapped[Optional[datetime]] = D()
    depends_on: Mapped[list] = J()
    criteria: Mapped[list] = J()
    output: Mapped[str] = T()
    engine: Mapped[str] = S(80)                      # ex.: "ia:groq/modelo" ou "local"
    blocked_reason: Mapped[str] = T()
    blocked_code: Mapped[str] = S(30)
    attempts: Mapped[int] = I()
    revisions: Mapped[int] = I()
    next_run_at: Mapped[datetime] = NOW(index=True)
    lease_until: Mapped[Optional[datetime]] = D()
    created_at: Mapped[datetime] = NOW()
    started_at: Mapped[Optional[datetime]] = D()
    finished_at: Mapped[Optional[datetime]] = D()


class TaskEvent(Base):
    __tablename__ = "task_events"
    id: Mapped[int] = PK()
    task_id: Mapped[int] = FK("tasks.id", False)
    agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    type: Mapped[str] = S(30)
    detail: Mapped[str] = T()
    data: Mapped[dict] = J(dict)
    at: Mapped[datetime] = NOW(index=True)


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = PK()
    task_id: Mapped[int] = FK("tasks.id", False)
    agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)      # avaliado
    reviewer_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    kind: Mapped[str] = S(20, "qualidade")           # qualidade | auditoria
    verdict: Mapped[str] = S(20)                     # aprovado | ajustes | reprovado
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    method: Mapped[str] = S(20, "regras")            # ia | regras
    checks: Mapped[list] = J()
    notes: Mapped[str] = T()
    at: Mapped[datetime] = NOW()


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[int] = PK()
    kind: Mapped[str] = S(40)
    title: Mapped[str] = S(300)
    detail: Mapped[str] = T()
    payload: Mapped[dict] = J(dict)
    audience: Mapped[str] = S(20, "owner")
    client_id: Mapped[Optional[int]] = FK("clients.id")
    task_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    requested_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = S(20, "pendente")          # pendente | aprovado | recusado
    note: Mapped[str] = T()
    decided_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = NOW()
    decided_at: Mapped[Optional[datetime]] = D()


# ---------- comunicação e memória ----------
class Channel(Base):
    __tablename__ = "channels"
    id: Mapped[int] = PK()
    slug: Mapped[str] = S(80, unique=True)
    name: Mapped[str] = S()
    kind: Mapped[str] = S(20)                        # comando | empresa | departamento | projeto | direto | reuniao
    unit_slug: Mapped[str] = S(40)
    project_id: Mapped[Optional[int]] = FK("projects.id")
    members: Mapped[list] = J()
    last_at: Mapped[Optional[datetime]] = D()


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = PK()
    channel_id: Mapped[int] = FK("channels.id", False)
    agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    to_agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    kind: Mapped[str] = S(20, "mensagem")            # mensagem | entrega | critica | ajuda | decisao | descoberta | ordem
    source: Mapped[str] = S(20, "sistema")           # ia | sistema | humano
    body: Mapped[str] = T()
    task_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    file_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    meta: Mapped[dict] = J(dict)
    at: Mapped[datetime] = NOW(index=True)


class Meeting(Base):
    __tablename__ = "meetings"
    id: Mapped[int] = PK()
    topic: Mapped[str] = S(400)
    context: Mapped[str] = T()
    client_id: Mapped[Optional[int]] = FK("clients.id")
    channel_id: Mapped[int] = mapped_column(Integer)
    participants: Mapped[list] = J()                 # [{agent_id, papel}]
    turn: Mapped[int] = I()
    status: Mapped[str] = S(20, "agendada")          # agendada | andamento | aguardando_ia | encerrada
    decision: Mapped[str] = T()
    created_at: Mapped[datetime] = NOW()
    ended_at: Mapped[Optional[datetime]] = D()


class Memory(Base):
    __tablename__ = "memories"
    id: Mapped[int] = PK()
    scope: Mapped[str] = S(20, "individual", index=True)  # individual | departamento | coletiva
    agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    unit_slug: Mapped[str] = S(40)
    client_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)  # conhecimento restrito ao cliente
    kind: Mapped[str] = S(30, "experiencia")         # experiencia|conhecimento|erro|solucao|procedimento|descoberta|tecnica
    title: Mapped[str] = S(300)
    content: Mapped[str] = T()
    tags: Mapped[list] = J()
    task_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = S(20, "ativa")             # proposta | ativa | arquivada
    uses: Mapped[int] = I()
    created_at: Mapped[datetime] = NOW()
    updated_at: Mapped[datetime] = NOW()


class File(Base):
    __tablename__ = "files"
    id: Mapped[int] = PK()
    client_id: Mapped[Optional[int]] = FK("clients.id")
    project_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    task_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    name: Mapped[str] = S(300)
    mime: Mapped[str] = S(100)
    size: Mapped[int] = I()
    public_token: Mapped[str] = S(64)                # só para mídia aprovada que a API da rede precisa baixar
    data_blob: Mapped[bytes] = deferred(mapped_column(LargeBinary))
    created_at: Mapped[datetime] = NOW()


# ---------- comercial ----------
class Lead(Base):
    __tablename__ = "leads"
    id: Mapped[int] = PK()
    company: Mapped[str] = S()
    segment: Mapped[str] = S()
    city: Mapped[str] = S()
    website: Mapped[str] = S(400)
    contact: Mapped[str] = S(300)
    stage: Mapped[str] = S(20, "novo")               # novo|qualificado|contato|proposta|negociacao|ganho|perdido
    value_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    source: Mapped[str] = S(300)
    score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    score_why: Mapped[str] = T()
    notes: Mapped[str] = T()
    next_action: Mapped[str] = S(300)
    next_at: Mapped[Optional[datetime]] = D()
    agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    client_id: Mapped[Optional[int]] = FK("clients.id")
    created_at: Mapped[datetime] = NOW()
    updated_at: Mapped[datetime] = NOW()


class LeadActivity(Base):
    __tablename__ = "lead_activities"
    id: Mapped[int] = PK()
    lead_id: Mapped[int] = FK("leads.id", False)
    kind: Mapped[str] = S(30, "nota")
    body: Mapped[str] = T()
    author: Mapped[str] = S(120)
    at: Mapped[datetime] = NOW()


class Contract(Base):
    __tablename__ = "contracts"
    id: Mapped[int] = PK()
    client_id: Mapped[int] = FK("clients.id", False)
    service: Mapped[str] = S()
    monthly_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = S(20, "ativo")
    start: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = NOW()


class Finance(Base):
    __tablename__ = "finance"
    id: Mapped[int] = PK()
    kind: Mapped[str] = S(20)                        # receita | despesa
    nature: Mapped[str] = S(20, "previsto")          # real | previsto | estimado
    amount_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    category: Mapped[str] = S(80)
    description: Mapped[str] = S(400)
    client_id: Mapped[Optional[int]] = FK("clients.id")
    project_id: Mapped[Optional[int]] = FK("projects.id")
    date: Mapped[datetime_date] = mapped_column(Date, default=lambda: now().date())      # o campo se chama date: o tipo usa outro nome
    evidence: Mapped[str] = T()
    created_by: Mapped[str] = S(120)
    created_at: Mapped[datetime] = NOW()


# ---------- redes sociais e crescimento ----------
class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = PK()
    client_id: Mapped[int] = FK("clients.id", False)
    platform: Mapped[str] = S(20)
    handle: Mapped[str] = S()
    external_id: Mapped[str] = S()
    token_enc: Mapped[str] = T()
    status: Mapped[str] = S(20, "aguardando")        # aguardando | conectada | manual | erro
    status_note: Mapped[str] = T()
    agent_ids: Mapped[list] = J()
    last_sync: Mapped[Optional[datetime]] = D()
    token_expires_at: Mapped[Optional[datetime]] = D()     # tokens do login do Instagram valem 60 dias e são renovados antes
    login: Mapped[Optional[str]] = S(20, "")               # "meta" = login unificado (graph.facebook.com); vazio = login do Instagram
    created_at: Mapped[datetime] = NOW()


class Metric(Base):
    __tablename__ = "metrics"
    __table_args__ = (UniqueConstraint("account_id", "day"),)
    id: Mapped[int] = PK()
    account_id: Mapped[int] = FK("accounts.id", False)
    day: Mapped[date] = mapped_column(Date)
    followers: Mapped[int] = mapped_column(BigInteger, default=0)
    posts: Mapped[int] = I()
    views: Mapped[int] = mapped_column(BigInteger, default=0)
    reach: Mapped[int] = mapped_column(BigInteger, default=0)
    likes: Mapped[int] = mapped_column(BigInteger, default=0)
    comments: Mapped[int] = mapped_column(BigInteger, default=0)
    shares: Mapped[int] = mapped_column(BigInteger, default=0)
    conversions: Mapped[int] = I()
    source: Mapped[str] = S(20, "manual")            # api | manual | csv


class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = PK()
    client_id: Mapped[int] = FK("clients.id", False)
    account_id: Mapped[Optional[int]] = FK("accounts.id")
    title: Mapped[str] = S(300)
    format: Mapped[str] = S(30, "imagem")            # imagem | video | reels | story | texto
    caption: Mapped[str] = T()
    hashtags: Mapped[list] = J()
    idea: Mapped[str] = T()
    file_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    task_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    experiment_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    variant: Mapped[str] = S(40)
    status: Mapped[str] = S(20, "rascunho")          # rascunho|aprovacao|aprovado|programado|publicado|erro|recusado
    scheduled_at: Mapped[Optional[datetime]] = D()
    published_at: Mapped[Optional[datetime]] = D()
    published_via: Mapped[str] = S(20)               # api | manual
    external_id: Mapped[str] = S()
    url: Mapped[str] = S(500)
    error: Mapped[str] = T()
    metrics: Mapped[dict] = J(dict)                  # views, retention, likes, comments, shares, saves
    created_at: Mapped[datetime] = NOW()


class Interaction(Base):
    __tablename__ = "interactions"
    id: Mapped[int] = PK()
    account_id: Mapped[int] = FK("accounts.id", False)
    external_id: Mapped[str] = S(index=True)
    kind: Mapped[str] = S(20, "comentario")          # comentario | mensagem
    author: Mapped[str] = S()
    text: Mapped[str] = T()
    category: Mapped[str] = S(30)                    # duvida|elogio|reclamacao|sugestao|interesse|outro
    status: Mapped[str] = S(20, "pendente")          # pendente | aprovacao | respondida | ignorada
    reply: Mapped[str] = T()
    at: Mapped[datetime] = NOW()


class Goal(Base):
    __tablename__ = "growth_goals"
    id: Mapped[int] = PK()
    account_id: Mapped[int] = FK("accounts.id", False, unique=True)
    target: Mapped[int] = I(1_000_000)
    step_target: Mapped[int] = I()
    step_due: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    baseline: Mapped[int] = I()
    strategy: Mapped[str] = T()
    reached: Mapped[list] = J()
    created_at: Mapped[datetime] = NOW()


class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[int] = PK()
    client_id: Mapped[Optional[int]] = FK("clients.id")
    title: Mapped[str] = S(300)
    hypothesis: Mapped[str] = T()
    metric: Mapped[str] = S(30, "retention")
    variants: Mapped[list] = J()                     # [{name, idea}]
    status: Mapped[str] = S(20, "planejado")         # planejado|rodando|inconclusivo|conclusivo
    result: Mapped[dict] = J(dict)
    learned: Mapped[str] = T()
    created_at: Mapped[datetime] = NOW()


class AdCampaign(Base):
    __tablename__ = "ad_campaigns"
    id: Mapped[int] = PK()
    client_id: Mapped[int] = FK("clients.id", False)
    name: Mapped[str] = S()
    platform: Mapped[str] = S(40)
    objective: Mapped[str] = S()
    audience: Mapped[str] = T()
    budget_cents: Mapped[int] = mapped_column(BigInteger, default=0)   # planejado pelo cliente; LENIX não gasta
    status: Mapped[str] = S(20, "plano")
    impressions: Mapped[int] = mapped_column(BigInteger, default=0)
    clicks: Mapped[int] = I()
    conversions: Mapped[int] = I()
    spend_cents: Mapped[int] = mapped_column(BigInteger, default=0)    # informado pelo cliente
    revenue_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    created_at: Mapped[datetime] = NOW()


class Competitor(Base):
    __tablename__ = "competitors"
    id: Mapped[int] = PK()
    client_id: Mapped[int] = FK("clients.id", False)
    name: Mapped[str] = S()
    url: Mapped[str] = S(400)
    youtube: Mapped[str] = S()
    notes: Mapped[str] = T()
    observed: Mapped[dict] = J(dict)
    observed_at: Mapped[Optional[datetime]] = D()


# ---------- núcleos especiais ----------
class Finding(Base):
    __tablename__ = "findings"
    id: Mapped[int] = PK()
    lab: Mapped[str] = S(30)                         # inovacao|viral|negocios|concorrencia|distribuicao|pesquisa
    title: Mapped[str] = S(400)
    content: Mapped[str] = T()
    url: Mapped[str] = S(500)
    evidence: Mapped[dict] = J(dict)
    status: Mapped[str] = S(20, "hipotese")          # hipotese | em_teste | comprovado | descartado
    client_id: Mapped[Optional[int]] = FK("clients.id")
    agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = NOW()


class Training(Base):
    __tablename__ = "trainings"
    id: Mapped[int] = PK()
    agent_id: Mapped[int] = FK("agents.id", False)
    evaluator_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    skill: Mapped[str] = S()
    difficulty: Mapped[str] = T()
    stage: Mapped[int] = I(1)
    steps: Mapped[list] = J()                        # [{n, nome, resultado, at}]
    status: Mapped[str] = S(20, "andamento")         # andamento | aguardando_ia | validado | reprovado
    evidence: Mapped[str] = T()
    task_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = NOW()
    updated_at: Mapped[datetime] = NOW()


class Proposal(Base):
    """Evolução organizacional e melhorias do próprio sistema."""
    __tablename__ = "proposals"
    id: Mapped[int] = PK()
    kind: Mapped[str] = S(30)                        # funcionario|cargo|departamento|andar|reorganizacao|capacitacao|substituicao|sistema|negocio
    title: Mapped[str] = S(300)
    rationale: Mapped[str] = T()
    checklist: Mapped[list] = J()                    # [{pergunta, resposta, ok}]
    payload: Mapped[dict] = J(dict)
    undo: Mapped[dict] = J(dict)
    status: Mapped[str] = S(20, "proposta")          # proposta|testada|aprovada|executada|recusada|revertida
    agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fingerprint: Mapped[str] = S(120, index=True)
    created_at: Mapped[datetime] = NOW()
    decided_at: Mapped[Optional[datetime]] = D()


class Simulation(Base):
    __tablename__ = "simulations"
    id: Mapped[int] = PK()
    question: Mapped[str] = S(400)
    client_id: Mapped[Optional[int]] = FK("clients.id")
    assumptions: Mapped[dict] = J(dict)
    options: Mapped[list] = J()
    results: Mapped[dict] = J(dict)
    created_at: Mapped[datetime] = NOW()


class SkillRepo(Base):
    """Avaliação de projetos do GitHub antes de qualquer instalação (9 etapas)."""
    __tablename__ = "skill_repos"
    id: Mapped[int] = PK()
    repo: Mapped[str] = S(unique=True)
    purpose: Mapped[str] = S(400)
    stars: Mapped[int] = I()
    license: Mapped[str] = S(60)
    pushed_at: Mapped[str] = S(40)
    report: Mapped[dict] = J(dict)
    risk: Mapped[str] = S(20)                        # baixo | medio | alto
    status: Mapped[str] = S(20, "avaliado")          # avaliado | testado | validado | instalado | rejeitado
    created_at: Mapped[datetime] = NOW()



class InstalledSkill(Base):
    """Skill de texto baixada do GitHub e aprovada pela auditoria. Funcionários consultam; ninguém executa."""
    __tablename__ = "installed_skills"
    __table_args__ = (UniqueConstraint("repo", "path"),)
    id: Mapped[int] = PK()
    repo_id: Mapped[Optional[int]] = FK("skill_repos.id")
    repo: Mapped[str] = S()
    path: Mapped[str] = S(400)
    title: Mapped[str] = S()
    summary: Mapped[str] = S(500)
    content: Mapped[str] = T()
    sha: Mapped[str] = S(60)
    license: Mapped[str] = S(60)
    units: Mapped[list] = J()
    tags: Mapped[list] = J()
    active: Mapped[bool] = B(True)
    uses: Mapped[int] = I()
    reviewer_id: Mapped[Optional[int]] = FK("agents.id")
    created_at: Mapped[datetime] = NOW()

class AuditFinding(Base):
    __tablename__ = "audit_findings"
    id: Mapped[int] = PK()
    subject: Mapped[str] = S(40)
    subject_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    severity: Mapped[str] = S(20, "media")           # baixa | media | alta
    title: Mapped[str] = S(300)
    detail: Mapped[str] = T()
    addressed_to: Mapped[str] = S(60, "diretoria")
    response: Mapped[str] = T()
    status: Mapped[str] = S(20, "aberto")            # aberto | respondido | encerrado
    agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fingerprint: Mapped[str] = S(160, index=True)
    created_at: Mapped[datetime] = NOW()


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = PK()
    kind: Mapped[str] = S(30)
    title: Mapped[str] = S(300)
    ref: Mapped[str] = S(80, index=True)
    client_id: Mapped[Optional[int]] = FK("clients.id")
    body: Mapped[dict] = J(dict)
    created_at: Mapped[datetime] = NOW()


# ---------- IA e infraestrutura ----------
class Provider(Base):
    __tablename__ = "providers"
    id: Mapped[int] = PK()
    name: Mapped[str] = S(80)
    preset: Mapped[str] = S(30)
    base_url: Mapped[str] = S(300)
    model: Mapped[str] = S(160)
    image_model: Mapped[str] = S(160)
    key_enc: Mapped[str] = T()
    enabled: Mapped[bool] = B(True)
    free_confirmed: Mapped[bool] = B()
    priority: Mapped[int] = I(1)
    rpm: Mapped[int] = I(5)
    rpd: Mapped[int] = I(80)
    status: Mapped[str] = S(20, "nao_testado")       # nao_testado | ok | erro | limite
    last_error: Mapped[str] = T()
    cooldown_until: Mapped[Optional[datetime]] = D()
    created_at: Mapped[datetime] = NOW()


class Usage(Base):
    __tablename__ = "usage"
    id: Mapped[int] = PK()
    provider_id: Mapped[int] = FK("providers.id", False)
    kind: Mapped[str] = S(20, "texto")
    ok: Mapped[bool] = B(True)
    tokens_in: Mapped[int] = I()
    tokens_out: Mapped[int] = I()
    ms: Mapped[int] = I()
    agent_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    task_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    at: Mapped[datetime] = NOW(index=True)


class OpLog(Base):
    __tablename__ = "oplog"
    id: Mapped[int] = PK()
    actor: Mapped[str] = S(120)
    action: Mapped[str] = S(60)
    entity: Mapped[str] = S(40)
    entity_id: Mapped[str] = S(40)
    detail: Mapped[str] = T()
    at: Mapped[datetime] = NOW(index=True)


class ErrorLog(Base):
    __tablename__ = "errors"
    id: Mapped[int] = PK()
    fingerprint: Mapped[str] = S(64, unique=True)
    source: Mapped[str] = S(80)
    message: Mapped[str] = T()
    trace: Mapped[str] = T()
    count: Mapped[int] = I(1)
    status: Mapped[str] = S(20, "aberto")
    first_at: Mapped[datetime] = NOW()
    last_at: Mapped[datetime] = NOW()


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON, default=dict)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = PK()
    client_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)  # nulo = proprietário
    title: Mapped[str] = S(300)
    body: Mapped[str] = T()
    link: Mapped[str] = S(200)
    read: Mapped[bool] = B()
    at: Mapped[datetime] = NOW()


class Backup(Base):
    __tablename__ = "backups"
    id: Mapped[int] = PK()
    size: Mapped[int] = I()
    sha256: Mapped[str] = S(64)
    rows: Mapped[int] = I()
    data_blob: Mapped[bytes] = deferred(mapped_column(LargeBinary))
    created_at: Mapped[datetime] = NOW()


class AiCache(Base):
    """Pedidos de IA atendidos pela própria página do Claude (modo navegador)."""
    __tablename__ = "ai_cache"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    system: Mapped[str] = T()
    messages: Mapped[list] = J()
    want_json: Mapped[bool] = B()
    status: Mapped[str] = S(20, "pendente")          # pendente | pronta | erro
    answer: Mapped[str] = T()
    error: Mapped[str] = T()
    created_at: Mapped[datetime] = NOW()


Index("ix_usage_prov_at", Usage.provider_id, Usage.at)
