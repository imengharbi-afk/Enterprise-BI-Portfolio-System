from flask import Flask, render_template, request, redirect, url_for, Response, jsonify
import oracledb, csv, io, smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
app = Flask(__name__)
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_USER = "leeonii2026@gmail.com"
SMTP_PASS = "nszdwuoszsnfpfgr"
def db():
    return oracledb.connect(user="system", password="oracle2026", dsn="127.0.0.1:1521/XEPDB1")
@app.route('/')
def index():
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT id_portfolio, name_portfolio, manager_name, status FROM system.Table_Portfolio ORDER BY id_portfolio DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('index.html', portfolios=rows)
@app.route('/new_portfolio_page')
def new_portfolio_page():
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT id_project, name_project, budget, kpi_financial FROM system.Table_Project")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('portfolio.html', available_projects=rows)
@app.route('/add_portfolio', methods=['POST'])
def add_portfolio():
    name = request.form.get('project_name') or '-Please enter a name-'
    manager = request.form.get('project_manager') or ''
    status = request.form.get('status') or 'Active'
    selected = request.form.getlist('selected_projects')
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT NVL(MAX(id_portfolio), 0) + 1 FROM system.Table_Portfolio")
    new_id = cur.fetchone()[0]
    cur.execute("INSERT INTO system.Table_Portfolio (id_portfolio, name_portfolio, manager_name, status) VALUES (:1,:2,:3,:4)", (new_id, name, manager, status))
    for pid_proj in selected:
        cur.execute("INSERT INTO system.Table_Project_Portfolio (id_project, id_portfolio) VALUES (:1,:2)", (pid_proj, new_id))  
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('index'))
@app.route('/portfolio/<int:pid>')
def portfolio_detail(pid):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT id_portfolio, name_portfolio, manager_name, status FROM system.Table_Portfolio WHERE id_portfolio=:1", (pid,))
    portfolio = cur.fetchone()
    if not portfolio:
        cur.close()
        conn.close()
        return "Portfolio not found", 404
    cur.execute("""
        SELECT p.id_project, p.name_project, p.budget, p.kpi_financial, p.customer, p.project_manager,
               p.start_date, p.end_date, p.phase, p.locations, p.plant_codes, p.project_status
        FROM system.Table_Project p
        JOIN system.Table_Project_Portfolio pp ON pp.id_project = p.id_project
        WHERE pp.id_portfolio = :1
    """, (pid,))
    projects = cur.fetchall()
    cur.execute("""
        SELECT p.id_project, p.name_project, p.budget, p.kpi_financial
        FROM system.Table_Project p
        WHERE p.id_project NOT IN (
            SELECT id_project FROM system.Table_Project_Portfolio WHERE id_portfolio = :1
        )
    """, (pid,))
    available = cur.fetchall()
    cur.execute("SELECT gate_name, requested_date, completed_on, completed_percent, follow_up_date, released_on, released_by, is_released FROM system.Table_Quality_Gates WHERE id_portfolio=:1", (pid,))
    gates = cur.fetchall()  
    cur.close()
    conn.close()
    return render_template('portfolio_detail.html', portfolio=portfolio, projects=projects, available_projects=available, gates=gates)
@app.route('/update_portfolio/<int:pid>', methods=['POST'])
def update_portfolio(pid):
    name = request.form.get('portfolio_name') or '-Please enter a name-'
    manager = request.form.get('portfolio_manager') or ''
    conn = db()
    cur = conn.cursor()
    cur.execute("UPDATE system.Table_Portfolio SET name_portfolio=:1, manager_name=:2 WHERE id_portfolio=:3", (name, manager, pid))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('portfolio_detail', pid=pid) + '#core-data')
@app.route('/delete_portfolio/<int:pid>', methods=['POST'])
def delete_portfolio(pid):
    conn = db()
    cur = conn.cursor()
    cur.execute("DELETE FROM system.Table_Quality_Gates WHERE id_portfolio=:1", (pid,))
    cur.execute("DELETE FROM system.Table_Project_Portfolio WHERE id_portfolio=:1", (pid,))
    cur.execute("DELETE FROM system.Table_Portfolio WHERE id_portfolio=:1", (pid,))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('index'))
@app.route('/assign_projects/<int:pid>', methods=['POST'])
def assign_projects(pid):
    selected = request.form.getlist('selected_projects')
    conn = db()
    cur = conn.cursor()
    
    for id_project in selected:
        cur.execute("SELECT COUNT(*) FROM system.Table_Project_Portfolio WHERE id_project=:1 AND id_portfolio=:2", (id_project, pid))
        if cur.fetchone()[0] == 0:
            cur.execute("INSERT INTO system.Table_Project_Portfolio (id_project, id_portfolio) VALUES (:1,:2)", (id_project, pid))    
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('portfolio_detail', pid=pid) + '#planning-objects')
@app.route('/remove_project/<int:pid>', methods=['POST'])
def remove_project(pid):
    data = request.get_json()
    conn = db()
    cur = conn.cursor()
    cur.execute("DELETE FROM system.Table_Project_Portfolio WHERE id_project=:1 AND id_portfolio=:2", (data.get('id_project'), pid))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({'status': 'ok'})
@app.route('/add_project_dynamic/<int:pid>', methods=['POST'])
def add_project_dynamic(pid):
    name = request.form.get('new_project_name')
    budget = request.form.get('new_project_budget') or 0
    
    if name:
        conn = db()
        cur = conn.cursor()
        cur.execute("SELECT NVL(MAX(id_project), 0) + 1 FROM system.Table_Project")
        next_id = cur.fetchone()[0]
        cur.execute("INSERT INTO system.Table_Project (id_project, name_project, budget, kpi_financial) VALUES (:1,:2,:3,1)", (next_id, name, budget))
        cur.execute("INSERT INTO system.Table_Project_Portfolio (id_project, id_portfolio) VALUES (:1,:2)", (next_id, pid))
        conn.commit()
        cur.close()
        conn.close()
        
    return redirect(url_for('portfolio_detail', pid=pid) + '#planning-objects')
@app.route('/save_gate/<int:pid>', methods=['POST'])
def save_gate(pid):
    d = request.get_json()
    gate_name = d.get('gate_name')
    completed_on = d.get('completed_on', '')
    completed_percent = d.get('completed_percent', '0%')
    is_released = d.get('is_released', 0)
    released_by = d.get('released_by', '')
    
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM system.Table_Quality_Gates WHERE id_portfolio=:1 AND gate_name=:2", (pid, gate_name))
    
    if cur.fetchone()[0]:
        cur.execute("UPDATE system.Table_Quality_Gates SET completed_on=:1, completed_percent=:2, is_released=:3, released_by=:4 WHERE id_portfolio=:5 AND gate_name=:6",
                    (completed_on, completed_percent, is_released, released_by, pid, gate_name))
    else:
        cur.execute("INSERT INTO system.Table_Quality_Gates (gate_name, requested_date, completed_on, completed_percent, released_by, is_released, id_portfolio) VALUES (:1,:2,:3,:4,:5,:6,:7)",
                    (gate_name, d.get('requested_date', ''), completed_on, completed_percent, released_by, is_released, pid))
                    
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({'status': 'ok'})
@app.route('/export_powerbi/<int:pid>')
def export_powerbi(pid):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT id_portfolio, name_portfolio, manager_name, status FROM system.Table_Portfolio WHERE id_portfolio=:1", (pid,))
    portfolio = cur.fetchone()
    
    cur.execute("""
        SELECT p.id_project, p.name_project, p.budget, p.kpi_financial, p.customer, p.project_manager,
               p.start_date, p.end_date, p.phase, p.locations, p.plant_codes, p.project_status
        FROM system.Table_Project p
        JOIN system.Table_Project_Portfolio pp ON pp.id_project = p.id_project
        WHERE pp.id_portfolio = :1
    """, (pid,))
    projects = cur.fetchall()
    cur.execute("SELECT gate_name, requested_date, completed_on, completed_percent, released_by, is_released FROM system.Table_Quality_Gates WHERE id_portfolio=:1", (pid,))
    gates = cur.fetchall()
    cur.close()
    conn.close()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['Portfolio ID', 'Portfolio Name', 'Manager', 'Status'])
    w.writerow([portfolio[0], portfolio[1], portfolio[2] or '', portfolio[3] or ''])
    w.writerow([])
    w.writerow(['Project ID', 'Name', 'Budget', 'KPI', 'Customer', 'Manager', 'Start', 'End', 'Phase', 'Locations', 'Plants', 'Status'])
    for p in projects: 
        w.writerow(list(p))      
    w.writerow([])
    w.writerow(['Gate Name', 'Requested', 'Completed On', 'Completed %', 'Released By', 'Is Released'])   
    for g in gates: 
        w.writerow(list(g))        
    csv_data = out.getvalue()
    out.close()
    return Response(csv_data, mimetype='text/csv', headers={'Content-Disposition': f'attachment; filename=portfolio_{pid}.csv'})
@app.route('/send_escalation/<int:pid>', methods=['POST'])
def send_escalation(pid):
    to_email = request.form.get('to_email') or SMTP_USER
    project_name = request.form.get('project_name')
    project_id = request.form.get('project_id')
    
    msg = MIMEMultipart()
    msg['From'] = SMTP_USER
    msg['To'] = to_email
    msg['Subject'] = f"Project Manager: {project_id}-01 {project_name}"
    msg.attach(MIMEText(f"Dear {to_email.split('@')[0]},\n\nWe would like to inform you the project {project_id}-01 {project_name} is escalated to BPR\n\nBest Regards.", 'plain'))   
    try:
        s = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        s.starttls()
        s.login(SMTP_USER, SMTP_PASS)
        s.send_message(msg)
        s.quit()
        return jsonify({'status': 'ok'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500
if __name__ == '__main__':
    app.run(debug=True, port=5001)
