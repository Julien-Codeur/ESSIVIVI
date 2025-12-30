from flask import Blueprint, request, jsonify, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime, timedelta
from models import db, Delivery, Agent, Client
from utils import role_required, send_email
from sqlalchemy import func, desc
import pandas as pd
from io import BytesIO
from reportlab.lib.pagesizes import letter, A4
from reportlab.pdfgen import canvas

reports_bp = Blueprint('reports', __name__)


@reports_bp.route('/daily', methods=['GET'])
@jwt_required()
@role_required('admin')
def daily_report():
    """
    Rapport journalier
    ---
    tags:
      - Reports
    security:
      - Bearer: []
    parameters:
      - name: date
        in: query
        type: string
        format: date
    responses:
      200:
        description: Rapport journalier
    """
    try:
        date_str = request.args.get('date')
        if date_str:
            target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        else:
            target_date = datetime.utcnow().date()
        
        # Statistiques du jour
        deliveries = Delivery.query.filter(
            func.date(Delivery.created_at) == target_date,
            Delivery.status == 'completed'
        ).all()
        
        total_deliveries = len(deliveries)
        total_amount = sum(d.amount for d in deliveries)
        
        # Par agent
        agent_stats = db.session.query(
            Agent,
            func.count(Delivery.id).label('count'),
            func.sum(Delivery.amount).label('amount')
        ).join(Delivery).filter(
            func.date(Delivery.created_at) == target_date,
            Delivery.status == 'completed'
        ).group_by(Agent.id).all()
        
        return jsonify({
            'date': target_date.isoformat(),
            'summary': {
                'total_deliveries': total_deliveries,
                'total_amount': float(total_amount)
            },
            'agents': [
                {
                    'agent': agent.to_dict(),
                    'deliveries': count,
                    'amount': float(amount)
                }
                for agent, count, amount in agent_stats
            ]
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@reports_bp.route('/weekly', methods=['GET'])
@jwt_required()
@role_required('admin')
def weekly_report():
    """Rapport hebdomadaire"""
    try:
        # 7 derniers jours
        end_date = datetime.utcnow().date()
        start_date = end_date - timedelta(days=7)
        
        daily_stats = db.session.query(
            func.date(Delivery.created_at).label('date'),
            func.count(Delivery.id).label('count'),
            func.sum(Delivery.amount).label('amount')
        ).filter(
            Delivery.created_at >= start_date,
            Delivery.status == 'completed'
        ).group_by(func.date(Delivery.created_at)).all()
        
        total_amount = sum(stat.amount for stat in daily_stats if stat.amount)
        total_deliveries = sum(stat.count for stat in daily_stats)
        
        return jsonify({
            'period': {
                'start': start_date.isoformat(),
                'end': end_date.isoformat()
            },
            'summary': {
                'total_deliveries': total_deliveries,
                'total_amount': float(total_amount)
            },
            'daily': [
                {
                    'date': stat.date.isoformat(),
                    'deliveries': stat.count,
                    'amount': float(stat.amount)
                }
                for stat in daily_stats
            ]
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@reports_bp.route('/monthly', methods=['GET'])
@jwt_required()
@role_required('admin')
def monthly_report():
    """Rapport mensuel"""
    try:
        month_str = request.args.get('month')  # Format: YYYY-MM
        if month_str:
            year, month = map(int, month_str.split('-'))
            start_date = datetime(year, month, 1)
        else:
            start_date = datetime.utcnow().replace(day=1)
        
        # Calculer la fin du mois
        if start_date.month == 12:
            end_date = start_date.replace(year=start_date.year + 1, month=1)
        else:
            end_date = start_date.replace(month=start_date.month + 1)
        
        deliveries = Delivery.query.filter(
            Delivery.created_at >= start_date,
            Delivery.created_at < end_date,
            Delivery.status == 'completed'
        ).all()
        
        total_amount = sum(d.amount for d in deliveries)
        
        return jsonify({
            'month': start_date.strftime('%Y-%m'),
            'summary': {
                'total_deliveries': len(deliveries),
                'total_amount': float(total_amount)
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@reports_bp.route('/export/excel', methods=['GET'])
@jwt_required()
@role_required('admin')
def export_excel():
    """
    Exporter rapport en Excel
    ---
    tags:
      - Reports
    security:
      - Bearer: []
    parameters:
      - name: start_date
        in: query
        type: string
      - name: end_date
        in: query
        type: string
    responses:
      200:
        description: Fichier Excel
    """
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        
        query = Delivery.query.filter_by(status='completed')
        
        if start_date:
            query = query.filter(Delivery.created_at >= datetime.strptime(start_date, '%Y-%m-%d'))
        if end_date:
            query = query.filter(Delivery.created_at <= datetime.strptime(end_date, '%Y-%m-%d'))
        
        deliveries = query.all()
        
        # Créer DataFrame
        data = []
        for d in deliveries:
            data.append({
                'Date': d.created_at.strftime('%Y-%m-%d %H:%M'),
                'Agent': f"{d.agent.first_name} {d.agent.last_name}",
                'Client': d.client.shop_name,
                'Montant': d.amount,
                'Statut': d.status
            })
        
        df = pd.DataFrame(data)
        
        # Créer fichier Excel en mémoire
        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Livraisons')
        
        output.seek(0)
        
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=f'rapport_essivi_{datetime.utcnow().strftime("%Y%m%d")}.xlsx'
        )
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@reports_bp.route('/export/pdf', methods=['GET'])
@jwt_required()
@role_required('admin')
def export_pdf():
    """Exporter rapport en PDF"""
    try:
        # Créer PDF simple
        buffer = BytesIO()
        p = canvas.Canvas(buffer, pagesize=A4)
        
        p.drawString(100, 800, "ESSIVI - Rapport de Livraisons")
        p.drawString(100, 780, f"Généré le: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}")
        
        # TODO: Ajouter les données du rapport
        
        p.showPage()
        p.save()
        
        buffer.seek(0)
        
        return send_file(
            buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f'rapport_essivi_{datetime.utcnow().strftime("%Y%m%d")}.pdf'
        )
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@reports_bp.route('/send-email', methods=['POST'])
@jwt_required()
@role_required('admin')
def send_report_email():
    """
    Envoyer rapport par email
    ---
    tags:
      - Reports
    security:
      - Bearer: []
    """
    try:
        data = request.get_json()
        email = data.get('email')
        report_type = data.get('report_type', 'daily')
        
        if not email:
            return jsonify({'error': 'Email is required'}), 400
        
        # Générer le rapport (simplifié)
        subject = f"ESSIVI - Rapport {report_type}"
        body = f"Votre rapport {report_type} est prêt."
        
        result = send_email(email, subject, body)
        
        if result['success']:
            return jsonify({'message': 'Report sent successfully'}), 200
        else:
            return jsonify({'error': result['error']}), 500
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
