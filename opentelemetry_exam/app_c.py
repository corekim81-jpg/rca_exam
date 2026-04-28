# app_c.py
from flask import Flask, jsonify

app = Flask(__name__)

@app.route('/')
def home():
    return jsonify({"service": "C", "status": "running"})

if __name__ == '__main__':
    print("✅ Service C 시작 (포트 3000)")
    app.run(host='0.0.0.0', port=3000)