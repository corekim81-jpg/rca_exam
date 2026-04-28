# app_a.py
from flask import Flask, jsonify
import requests
import time

app = Flask(__name__)

@app.route('/')
def home():
    return jsonify({"service": "A", "status": "running"})

@app.route('/call-b')
def call_b():
    try:
        # Service B 호출
        response = requests.get('http://localhost:8080/')
        return jsonify({
            "service": "A",
            "called": "B",
            "b_response": response.json()
        })
    except Exception as e:
        return jsonify({"error": str(e)})

if __name__ == '__main__':
    print("✅ Service A 시작 (포트 5000)")
    app.run(host='0.0.0.0', port=5000)