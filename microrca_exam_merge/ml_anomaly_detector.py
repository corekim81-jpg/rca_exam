# ml_anomaly_detector.py
import json
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from collections import defaultdict
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
import pickle
import os

class MLAnomalyDetector:
    """ML 기반 이상 탐지: Isolation Forest 사용"""
    
    def __init__(self, model_file="anomaly_model.pkl", contamination=0.05):
        """
        Args:
            model_file: 학습된 모델 파일 경로
            contamination: 예상 이상치 비율 (기본 5%)
        """
        self.model_file = model_file
        self.contamination = contamination
        self.model = None
        self.scaler = None
        self.feature_names = None
        
        # 모델 로드 시도
        self._load_model()
    
    def _load_model(self):
        """저장된 모델 로드"""
        if os.path.exists(self.model_file):
            try:
                with open(self.model_file, 'rb') as f:
                    data = pickle.load(f)
                    self.model = data['model']
                    self.scaler = data['scaler']
                    self.feature_names = data['feature_names']
                print(f"✅ 학습된 모델 로드 완료: {self.model_file}")
            except Exception as e:
                print(f"⚠️  모델 로드 실패: {e}")
                self.model = None
        else:
            print(f"⚠️  모델 파일 없음. 학습 필요: {self.model_file}")
    
    def _save_model(self):
        """모델 저장"""
        try:
            with open(self.model_file, 'wb') as f:
                pickle.dump({
                    'model': self.model,
                    'scaler': self.scaler,
                    'feature_names': self.feature_names
                }, f)
            print(f"✅ 모델 저장 완료: {self.model_file}")
        except Exception as e:
            print(f"❌ 모델 저장 실패: {e}")
    
    def parse_traces_to_timeseries(self, trace_file="microraca_traces.json", 
                                   window_minutes=5, aggregation_interval='1min'):
        """
        trace 로그를 시계열 feature로 변환
        
        Args:
            trace_file: microraca_traces.json 파일
            window_minutes: 분석할 시간 윈도우
            aggregation_interval: 집계 간격 (1min, 5min 등)
        
        Returns:
            DataFrame: 시계열 feature
        """
        try:
            with open(trace_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except FileNotFoundError:
            print(f"❌ 파일을 찾을 수 없습니다: {trace_file}")
            return pd.DataFrame()
        
        traces = data.get("traces", [])
        if not traces:
            print("⚠️  trace 데이터가 비어있습니다.")
            return pd.DataFrame()
        
        # DataFrame 변환
        df = pd.DataFrame(traces)
        
        # timestamp 파싱
        try:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
        except:
            print("❌ timestamp 파싱 실패")
            return pd.DataFrame()
        
        # 최근 데이터만 필터링
        cutoff = datetime.now() - timedelta(minutes=window_minutes)
        df = df[df['timestamp'] >= cutoff]
        
        if len(df) == 0:
            print("⚠️  최근 데이터 없음")
            return pd.DataFrame()
        
        # edge 컬럼 생성
        df['edge'] = df['source_service'] + '->' + df['target_service']
        
        # unknown 제외
        df = df[(df['source_service'] != 'unknown') & (df['target_service'] != 'unknown')]
        
        # 시간대별 집계
        features_list = []
        
        for edge in df['edge'].unique():
            edge_df = df[df['edge'] == edge].copy()
            
            # 시간대별 집계 (aggregation_interval 간격)
            edge_df.set_index('timestamp', inplace=True)
            
            agg_df = edge_df.resample(aggregation_interval).agg({
                'duration_ms': ['mean', 'std', 'min', 'max', 'count'],
                'is_error': 'sum'
            })
            
            # 컬럼명 정리
            agg_df.columns = ['latency_mean', 'latency_std', 'latency_min', 
                             'latency_max', 'request_count', 'error_count']
            
            # NaN 처리 (데이터 없는 시간대)
            agg_df.fillna(0, inplace=True)
            
            # 추가 Feature 생성
            agg_df['error_rate'] = np.where(
                agg_df['request_count'] > 0,
                agg_df['error_count'] / agg_df['request_count'],
                0
            )
            
            agg_df['throughput'] = agg_df['request_count'] / (
                pd.Timedelta(aggregation_interval).total_seconds() / 60
            )  # requests per minute
            
            # Lag Features (이전 시간대 값)
            agg_df['latency_mean_lag1'] = agg_df['latency_mean'].shift(1)
            agg_df['latency_mean_lag2'] = agg_df['latency_mean'].shift(2)
            
            # Rolling Statistics (이동 평균/표준편차)
            agg_df['latency_rolling_mean'] = agg_df['latency_mean'].rolling(
                window=3, min_periods=1
            ).mean()
            agg_df['latency_rolling_std'] = agg_df['latency_mean'].rolling(
                window=3, min_periods=1
            ).std()
            
            # edge 정보 추가
            agg_df['edge'] = edge
            agg_df.reset_index(inplace=True)
            
            features_list.append(agg_df)
        
        if not features_list:
            return pd.DataFrame()
        
        # 모든 edge 데이터 결합
        features = pd.concat(features_list, ignore_index=True)
        
        # NaN 처리 (lag, rolling 때문에 생김)
        features.fillna(0, inplace=True)
        
        return features
    
    def train(self, trace_file="microraca_traces.json", training_days=7):
        """
        정상 데이터로 모델 학습
        
        Args:
            trace_file: 학습용 trace 파일 (정상 기간 데이터)
            training_days: 학습에 사용할 기간 (일)
        """
        print("\n" + "=" * 60)
        print(f"🤖 ML 모델 학습 시작")
        print("=" * 60)
        
        # Feature 추출 (전체 기간)
        features = self.parse_traces_to_timeseries(
            trace_file=trace_file,
            window_minutes=training_days * 24 * 60,  # 전체 기간
            aggregation_interval='5min'
        )
        
        if len(features) == 0:
            print("❌ 학습 데이터 없음")
            return False
        
        print(f"\n📊 학습 데이터:")
        print(f"   샘플 수: {len(features)}개")
        print(f"   엣지 수: {features['edge'].nunique()}개")
        print(f"   기간: {features['timestamp'].min()} ~ {features['timestamp'].max()}")
        
        # Feature 선택
        self.feature_names = [
            'latency_mean', 'latency_std', 'latency_min', 'latency_max',
            'error_rate', 'throughput',
            'latency_mean_lag1', 'latency_mean_lag2',
            'latency_rolling_mean', 'latency_rolling_std'
        ]
        
        X = features[self.feature_names].values
        
        # 정규화
        self.scaler = StandardScaler()
        X_scaled = self.scaler.fit_transform(X)
        
        # Isolation Forest 학습
        print(f"\n🔧 Isolation Forest 학습 중...")
        self.model = IsolationForest(
            contamination=self.contamination,
            random_state=42,
            n_estimators=100,
            max_samples='auto',
            n_jobs=-1
        )
        self.model.fit(X_scaled)
        
        # 학습 데이터 검증
        predictions = self.model.predict(X_scaled)
        anomaly_count = np.sum(predictions == -1)
        anomaly_ratio = anomaly_count / len(predictions)
        
        print(f"\n✅ 학습 완료!")
        print(f"   이상치 탐지 수: {anomaly_count}개 ({anomaly_ratio*100:.2f}%)")
        print(f"   설정 contamination: {self.contamination*100:.2f}%")
        
        # 모델 저장
        self._save_model()
        
        return True
    
    def detect_anomalies(self, trace_file="microraca_traces.json", window_minutes=5):
        """
        실시간 이상 탐지
        
        Args:
            trace_file: 분석할 trace 파일
            window_minutes: 분석 윈도우 (분)
        
        Returns:
            anomalies: 이상 목록
            normal_count: 정상 엣지 개수
        """
        if self.model is None:
            print("❌ 학습된 모델이 없습니다. train() 먼저 실행하세요.")
            return [], 0
        
        # Feature 추출
        features = self.parse_traces_to_timeseries(
            trace_file=trace_file,
            window_minutes=window_minutes,
            aggregation_interval='1min'
        )
        
        if len(features) == 0:
            return [], 0
        
        # 엣지별 최신 데이터만 사용
        latest_features = features.groupby('edge').tail(1).reset_index(drop=True)
        
        X = latest_features[self.feature_names].values
        X_scaled = self.scaler.transform(X)
        
        # 예측
        predictions = self.model.predict(X_scaled)
        anomaly_scores = self.model.score_samples(X_scaled)  # 낮을수록 이상
        
        anomalies = []
        normal_count = 0
        
        for idx, row in latest_features.iterrows():
            edge = row['edge']
            pred = predictions[idx]
            score = anomaly_scores[idx]
            
            if pred == -1:  # 이상 탐지
                # 어떤 Feature가 이상한지 분석
                reasons = []
                
                if row['latency_mean'] > 500:
                    reasons.append(f"높은 레이턴시 ({row['latency_mean']:.1f}ms)")
                
                if row['error_rate'] > 0.1:
                    reasons.append(f"높은 에러율 ({row['error_rate']*100:.1f}%)")
                
                if row['latency_std'] > 200:
                    reasons.append(f"높은 변동성 (std={row['latency_std']:.1f})")
                
                if not reasons:
                    reasons.append("패턴 이상")
                
                # 심각도 (anomaly score 기반)
                if score < -0.3:
                    severity = "high"
                elif score < -0.2:
                    severity = "medium"
                else:
                    severity = "low"
                
                anomalies.append({
                    "edge": edge,
                    "current_latency": row['latency_mean'],
                    "current_error_rate": row['error_rate'],
                    "anomaly_score": score,
                    "reasons": reasons,
                    "severity": severity,
                    "sample_count": int(row['request_count'])
                })
            else:
                normal_count += 1
        
        return anomalies, normal_count
    
    def run_analysis(self, trace_file="microraca_traces.json", window_minutes=5):
        """전체 분석 실행"""
        print("\n" + "=" * 60)
        print(f"🤖 ML 기반 이상 탐지 분석 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 60)
        
        if self.model is None:
            print("\n❌ 학습된 모델이 없습니다.")
            print("   먼저 train() 메서드로 정상 데이터를 학습하세요.")
            return {"status": "no_model"}
        
        # 이상 탐지
        anomalies, normal_count = self.detect_anomalies(trace_file, window_minutes)
        
        total_edges = len(anomalies) + normal_count
        
        print(f"\n📊 분석 데이터:")
        print(f"   대상 파일: {trace_file}")
        print(f"   분석 윈도우: 최근 {window_minutes}분")
        print(f"   분석 대상 엣지: {total_edges}개")
        
        if total_edges == 0:
            print(f"\n⚠️  데이터 부족")
            return {"status": "insufficient_data"}
        
        # 결과 출력
        print(f"\n📈 분석 결과:")
        print(f"   정상: {normal_count}개")
        print(f"   이상: {len(anomalies)}개")
        
        if len(anomalies) == 0:
            print("\n✅ 모든 서비스 정상 동작 중")
            return {
                "status": "normal",
                "normal_count": normal_count,
                "total_edges": total_edges
            }
        
        # 이상 상세 출력
        print(f"\n🚨 이상 탐지됨!")
        print("=" * 60)
        
        severity_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}
        
        for i, anomaly in enumerate(sorted(anomalies, 
                                          key=lambda x: x['anomaly_score']), 1):
            emoji = severity_emoji.get(anomaly['severity'], "⚪")
            
            print(f"\n{emoji} [{i}] {anomaly['edge']}")
            print(f"    심각도: {anomaly['severity'].upper()}")
            print(f"    이상 점수: {anomaly['anomaly_score']:.3f}")
            print(f"    샘플 수: {anomaly['sample_count']}개")
            print(f"    이유: {', '.join(anomaly['reasons'])}")
            print(f"    현재 레이턴시: {anomaly['current_latency']:.2f}ms")
            print(f"    현재 에러율: {anomaly['current_error_rate']*100:.1f}%")
        
        return {
            "status": "anomaly",
            "anomalies": anomalies,
            "normal_count": normal_count,
            "total_edges": total_edges
        }


# 사용 예제
if __name__ == "__main__":
    detector = MLAnomalyDetector(
        model_file="anomaly_model.pkl",
        contamination=0.05  # 5% 이상치 예상
    )
    
    # 1단계: 모델 학습 (정상 기간 데이터로 한 번만)
    # detector.train(
    #     trace_file="microraca_traces.json",
    #     training_days=7  # 최근 7일 정상 데이터
    # )
    
    # 2단계: 실시간 이상 탐지
    results = detector.run_analysis(
        trace_file="microraca_traces.json",
        window_minutes=5
    )
    
    # 결과 활용
    if results["status"] == "anomaly":
        print(f"\n⚠️  총 {len(results['anomalies'])}개 이상 탐지")
    elif results["status"] == "normal":
        print("\n✅ 시스템 정상")
    elif results["status"] == "no_model":
        print("\n🔧 모델 학습 필요")