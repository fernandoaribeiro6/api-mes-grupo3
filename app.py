from flask import Flask, jsonify, request
from db_connection import (
    get_active_production_orders,
    get_latest_oee_metrics,
    update_piece_status,
    increment_active_order,
    insert_telemetry_log,
    get_telemetry_history,
    insert_piece_traceability,
    get_traceability_by_qrcode
)

app = Flask(__name__)

# ==========================================
# ROTAS DA API - SPRINT 1 & 2 (LEGADO ATIVO)
# ==========================================

@app.route('/', methods=['GET'])
def index():
    """Rota de boas-vindas / Health check."""
    return jsonify({
        "status": "online",
        "microsservico": "API MES - Grupo 3",
        "endpoints_disponiveis": [
            "/api/ordens (GET)",
            "/api/oee (GET)",
            "/api/rastreabilidade (POST)",
            "/api/iot/telemetry (POST)",
            "/api/iot/telemetry/history (GET)",
            "/api/mes/traceability (GET, POST)"
        ]
    }), 200


@app.route('/api/oee', methods=['GET'])
def api_get_oee():
    """Retorna os dados do OEE para o Dashboard (Grupo 4)."""
    oee_data = get_latest_oee_metrics()

    if oee_data:
        return jsonify(oee_data), 200
    return jsonify({"erro": "Nenhum dado de OEE encontrado ou falha na base de dados."}), 503


@app.route('/api/ordens', methods=['GET'])
def api_get_ordens():
    """Retorna a lista de Ordens de Produção ativas."""
    orders = get_active_production_orders()
    return jsonify({"ordens_ativas": orders, "total": len(orders)}), 200


@app.route('/api/rastreabilidade', methods=['POST'])
def api_atualizar_peca():
    """
    Recebe um sinal do Cobot/Câmara (Grupo 2) para atualizar o estado da peça (Sprint 2).
    """
    dados = request.get_json(silent=True)

    if not dados or not all(k in dados for k in ("qr_code", "estacao", "status")):
        return jsonify({"erro": "Dados incompletos. Envie qr_code, estacao e status."}), 400

    sucesso = update_piece_status(dados["qr_code"], dados["estacao"], dados["status"])

    if sucesso:
        if str(dados.get("status", "")).upper() == "APROVADA":
            increment_active_order()

        return jsonify({"mensagem": f"Peça {dados['qr_code']} processada e produção atualizada!"}), 200

    return jsonify({"erro": "Falha ao atualizar a peça na base de dados."}), 500


# ==========================================
# SPRINT 3 - TELEMETRIA (IOT-SERVICE)
# ==========================================

@app.route('/api/iot/telemetry', methods=['POST'])
def ingest_telemetry():
    """Persiste o envelope JSON de telemetria (G1) em telemetry_logs."""
    dados = request.get_json(silent=True)
    if not dados:
        return jsonify({"erro": "Payload JSON inválido ou vazio."}), 400

    sucesso = insert_telemetry_log(dados)
    if sucesso:
        return jsonify({"mensagem": "Telemetria persistida com sucesso."}), 201
    return jsonify({"erro": "Falha ao persistir telemetria na base de dados."}), 500


@app.route('/api/iot/telemetry/history', methods=['GET'])
def telemetry_history():
    """Consulta o histórico de telemetria com janela temporal e paginação."""
    try:
        minutes = int(request.args.get('minutes', 60))
        limit = min(int(request.args.get('limit', 100)), 500)
        offset = int(request.args.get('offset', 0))
    except ValueError:
        return jsonify({"erro": "Parâmetros minutes, limit e offset devem ser inteiros."}), 400

    registros = get_telemetry_history(minutes=minutes, limit=limit, offset=offset)
    return jsonify({
        "janela_minutos": minutes,
        "limit": limit,
        "offset": offset,
        "total_retornado": len(registros),
        "dados": registros
    }), 200


# ==========================================
# SPRINT 3 - RASTREABILIDADE ÚNICA (COBOT G2)
# ==========================================

@app.route('/api/mes/traceability', methods=['POST'])
def create_traceability():
    """Regista eventos de inspeção do cobot garantindo unicidade por correlation_id."""
    dados = request.get_json(silent=True)
    if not dados:
        return jsonify({"erro": "Payload JSON inválido ou vazio."}), 400

    qr_code = dados.get("qrCode") or dados.get("qr_code")
    if not dados.get("correlation_id") or not qr_code or not dados.get("resultado"):
        return jsonify({
            "erro": "Campos obrigatórios: correlation_id, qrCode (ou qr_code) e resultado."
        }), 400

    status_op, detalhe = insert_piece_traceability(dados)
    if status_op == "OK":
        return jsonify({"mensagem": "Evento de rastreabilidade registado.", "registro": detalhe}), 201
    if status_op == "DUPLICATE":
        return jsonify({"erro": detalhe}), 409
    return jsonify({"erro": "Falha ao gravar rastreabilidade.", "detalhe": detalhe}), 500


@app.route('/api/mes/traceability', methods=['GET'])
def list_traceability():
    """Consulta o histórico de rastreabilidade pelo código QR da peça."""
    qr_code = request.args.get('qrCode') or request.args.get('qr_code')
    if not qr_code:
        return jsonify({"erro": "Informe o parâmetro qrCode na consulta."}), 400

    eventos = get_traceability_by_qrcode(qr_code)
    return jsonify({
        "qrCode": qr_code,
        "total": len(eventos),
        "eventos": eventos
    }), 200


# ==========================================
# INICIALIZAÇÃO DO SERVIDOR
# ==========================================
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)