import os
from dotenv import load_dotenv
from supabase import create_client, Client
from datetime import datetime, timezone, timedelta

# Carrega as variáveis do ficheiro .env
load_dotenv()

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")

# Inicializa o cliente Supabase (Comunicação via HTTPS / Porta 443 - Imune a bloqueios)
try:
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
except Exception as e:
    print(f"❌ Erro ao inicializar o Supabase: {e}")
    supabase = None

def get_latest_oee_metrics():
    """Lê os dados de OEE via pedido web seguro."""
    if not supabase:
        return None
    try:
        response = supabase.table('oee_metrics').select('*').order('id', desc=True).limit(1).execute()
        if response.data:
            return response.data[0]
        return None
    except Exception as e:
        print(f"❌ Erro ao buscar OEE: {e}")
        return None

def get_active_production_orders():
    """Lê as ordens de produção ativas."""
    if not supabase:
        return []
    try:
        response = supabase.table('production_orders').select('*').eq('status', 'ACTIVE').execute()
        return response.data
    except Exception as e:
        print(f"❌ Erro ao buscar ordens: {e}")
        return []

def update_piece_status(qr_code, estacao, status):
    """Atualiza o estado de uma peça. Se a peça não existir, cria uma nova."""
    if not supabase:
        return False
    try:
        # 1. Verifica se a peça já existe pelo qr_code
        verificacao = supabase.table('pieces').select('id').eq('qr_code', qr_code).execute()
        
        if verificacao.data:
            # Se a peça já existe, faz UPDATE
            response = supabase.table('pieces').update({
                "estacao": estacao, 
                "status": status
            }).eq('qr_code', qr_code).execute()
        else:
            # Se não existe, faz INSERT
            response = supabase.table('pieces').insert({
                "qr_code": qr_code,
                "estacao": estacao, 
                "status": status
            }).execute()
            
        return len(response.data) > 0
    except Exception as e:
        print(f"❌ Erro ao atualizar/inserir peça: {e}")
        return False

def increment_active_order():
    """Procura a ordem de produção ativa e soma +1 à quantidade produzida."""
    if not supabase:
        return False
    try:
        response = supabase.table('production_orders').select('*').eq('status', 'ACTIVE').execute()
        
        if not response.data:
            print("Nenhuma ordem ativa encontrada para atualizar.")
            return False
            
        ordem_ativa = response.data[0]
        id_ordem = ordem_ativa['id']
        
        # Adapte 'quantidade_produzida' para o nome exato da coluna no Supabase se necessário
        qtd_atual = ordem_ativa.get('quantidade_produzida', 0) 
        nova_qtd = qtd_atual + 1

        update_resp = supabase.table('production_orders').update({
            "quantidade_produzida": nova_qtd
        }).eq('id', id_ordem).execute()

        return len(update_resp.data) > 0
    except Exception as e:
        print(f"❌ Erro ao atualizar ordem de produção: {e}")
        return False

def insert_telemetry_log(payload):
    """Persiste o envelope JSON de telemetria (G1) em telemetry_logs com timestamp UTC."""
    if not supabase:
        return False
    try:
        # Aceita tanto o formato padrão quanto o JSON fixo do Teste B do G1
        motor_ligado = payload.get("motorLigado", payload.get("motorEsteira1", False))
        emergencia = payload.get("emergencia", payload.get("emergenciaEstoque", False))

        status = payload.get("status")
        if status is None and "statusEstoqueOk" in payload:
            status = "OK" if payload["statusEstoqueOk"] else "FAULT"

        registro = {
            "timestamp": payload.get("timestamp") or datetime.now(timezone.utc).isoformat(),
            "estacao": payload.get("estacao", "Estoque"),
            "status": status or "RUNNING",
            "motor_ligado": bool(motor_ligado),
            "peca_atual": payload.get("pecaAtual", payload.get("peca_atual")),
            "pos_estoque": payload.get("posEstoque", payload.get("pos_estoque")),
            "garra_fechada": bool(payload.get("garraFechada", payload.get("garra_fechada", False))),
            "emergencia": bool(emergencia),
            "raw_payload": payload
        }

        response = supabase.table("telemetry_logs").insert(registro).execute()
        return len(response.data) > 0
    except Exception as e:
        print(f"❌ Erro ao gravar telemetria: {e}")
        return False


def get_telemetry_history(minutes=60, limit=100, offset=0):
    """Busca o histórico de telemetria dentro da janela solicitada com paginação."""
    if not supabase:
        return []
    try:
        limite_tempo = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
        response = (
            supabase.table("telemetry_logs")
            .select("*")
            .gte("timestamp", limite_tempo)
            .order("timestamp", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )
        return response.data
    except Exception as e:
        print(f"❌ Erro ao buscar histórico de telemetria: {e}")
        return []


def insert_piece_traceability(payload):
    """Grava evento de inspeção do cobot garantindo unicidade por correlation_id."""
    if not supabase:
        return "ERROR", "Supabase não inicializado"
    try:
        agora_utc = datetime.now(timezone.utc).isoformat()
        registro = {
            "correlation_id": payload["correlation_id"],
            "qr_code": payload.get("qrCode") or payload.get("qr_code"),
            "estacao": payload.get("estacao", "Montagem"),
            "resultado": payload["resultado"],
            "pontuacao_qualidade": payload.get("pontuacaoQualidade", payload.get("pontuacao_qualidade")),
            "entrada_em": payload.get("entrada_em", agora_utc),
            "saida_em": payload.get("saida_em", agora_utc)
        }

        response = supabase.table("pieces_traceability").insert(registro).execute()
        return "OK", response.data[0]
    except Exception as e:
        erro_texto = str(e)
        if "23505" in erro_texto or "duplicate key" in erro_texto.lower():
            return "DUPLICATE", "correlation_id já registrado"
        print(f"❌ Erro ao gravar rastreabilidade: {e}")
        return "ERROR", erro_texto


def get_traceability_by_qrcode(qr_code):
    """Retorna todos os eventos de inspeção vinculados a um qrCode."""
    if not supabase:
        return []
    try:
        response = (
            supabase.table("pieces_traceability")
            .select("*")
            .eq("qr_code", qr_code)
            .order("created_at", desc=True)
            .execute()
        )
        return response.data
    except Exception as e:
        print(f"❌ Erro ao consultar rastreabilidade: {e}")
        return []


# ==========================================
# TESTE DE LIGAÇÃO
# ==========================================

if __name__ == '__main__':
    print("======================================================================")
    print("   TESTE DE CONEXÃO HTTPS SUPABASE - APLICAÇÃO WEB INDÚSTRIA 4.0")
    print("======================================================================")
    
    ordens = get_active_production_orders()
    if ordens is not None:
        print(f"✅ Conexão bem sucedida! Ordens ativas encontradas: {len(ordens)}")
    else:
        print("❌ Falha na conexão ou nenhuma ordem encontrada.")