# app_b.py
from flask import Flask, jsonify
import requests
import time

app = Flask(__name__)

@app.route('/')
def home():
    return jsonify({"service": "B", "status": "running"})

@app.route('/call-c')
def call_c():
    try:
        # Service C 호출
        response = requests.get('http://localhost:3000/')
        return jsonify({
            "service": "B",
            "called": "C",
            "c_response": response.json()
        })
    except Exception as e:
        return jsonify({"error": str(e)})

if __name__ == '__main__':
    print("✅ Service B 시작 (포트 8080)")
    app.run(host='0.0.0.0', port=8080)