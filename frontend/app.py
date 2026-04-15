from flask import Flask, render_template, send_from_directory
import os

app = Flask(__name__, template_folder='templates', static_folder='static')

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/builder')
@app.route('/builder/<form_id>')
def builder(form_id=None):
    return render_template('builder.html')

@app.route('/admin')
def admin():
    return render_template('admin.html')

@app.route('/admin/forms/<form_id>')
def admin_form_detail(form_id):
    return render_template('admin_form.html')

@app.route('/f/<form_id>')
def public_form(form_id):
    return render_template('public_form.html')

if __name__ == '__main__':
    app.run(debug=True, port=5000)
