# lstm_anomaly_detector.py
import json
import os
import pickle
from collections import defaultdict
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset

DEF_SEQ_LEN = 2
# seq_length = 2
# window_minutes
DEF_WIN_MIN = 10


class LSTMAutoencoder(nn.Module):
    """LSTM Autoencoder for time series anomaly detection"""

    def __init__(self, input_dim, hidden_dim=64, num_layers=2, dropout=0.2):
        super(LSTMAutoencoder, self).__init__()

        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers

        # Encoder
        self.encoder = nn.LSTM(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0,
        )

        # Decoder
        self.decoder = nn.LSTM(
            input_size=hidden_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0,
        )

        # Output layer
        self.output_layer = nn.Linear(hidden_dim, input_dim)

    def forward(self, x):
        # x: (batch, seq_len, features)

        # Encode
        encoded, (hidden, cell) = self.encoder(x)

        # Decode
        decoded, _ = self.decoder(encoded, (hidden, cell))

        # Output
        output = self.output_layer(decoded)

        return output


class TimeSeriesDataset(Dataset):
    """시계열 시퀀스 데이터셋"""

    def __init__(self, sequences):
        self.sequences = torch.FloatTensor(sequences)

    def __len__(self):
        return len(self.sequences)

    def __getitem__(self, idx):
        return self.sequences[idx]


class LSTMAnomalyDetector:
    """LSTM Autoencoder 기반 이상 탐지"""

    def __init__(
        self,
        model_file="lstm_anomaly_model.pkl",
        seq_length=DEF_SEQ_LEN,
        hidden_dim=64,
        num_layers=2,
    ):
        """
        Args:
            model_file: 저장할 모델 파일
            seq_length: 시퀀스 길이 (타임스텝 개수)
            hidden_dim: LSTM hidden dimension
            num_layers: LSTM 레이어 수
        """
        self.model_file = model_file
        self.seq_length = seq_length
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers

        self.model = None
        self.feature_names = None
        self.feature_mean = None
        self.feature_std = None
        self.threshold = None

        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        # 모델 로드 시도
        self._load_model()

    def _load_model(self):
        """저장된 모델 로드"""
        if os.path.exists(self.model_file):
            try:
                data = torch.load(self.model_file, map_location=self.device)

                input_dim = len(data["feature_names"])
                self.model = LSTMAutoencoder(
                    input_dim=input_dim,
                    hidden_dim=data["hidden_dim"],
                    num_layers=data["num_layers"],
                ).to(self.device)

                self.model.load_state_dict(data["model_state"])
                self.model.eval()

                self.feature_names = data["feature_names"]
                self.feature_mean = data["feature_mean"]
                self.feature_std = data["feature_std"]
                self.threshold = data["threshold"]

                print(f"✅ LSTM 모델 로드 완료: {self.model_file}")
                print(f"   디바이스: {self.device}")
            except Exception as e:
                print(f"⚠️  모델 로드 실패: {e}")
                self.model = None
        else:
            print(f"⚠️  모델 파일 없음. 학습 필요: {self.model_file}")

    def _save_model(self):
        """모델 저장"""
        try:
            torch.save(
                {
                    "model_state": self.model.state_dict(),
                    "feature_names": self.feature_names,
                    "feature_mean": self.feature_mean,
                    "feature_std": self.feature_std,
                    "threshold": self.threshold,
                    "hidden_dim": self.hidden_dim,
                    "num_layers": self.num_layers,
                },
                self.model_file,
            )
            print(f"✅ LSTM 모델 저장 완료: {self.model_file}")
        except Exception as e:
            print(f"❌ 모델 저장 실패: {e}")

    def parse_traces_to_timeseries(
        self,
        trace_file="microraca_traces.json",
        window_minutes=None,
        aggregation_interval="1min",
    ):
        """trace 로그를 시계열 feature로 변환"""
        try:
            with open(trace_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            print(f"❌ 파일을 찾을 수 없습니다: {trace_file}")
            return pd.DataFrame()

        traces = data.get("traces", [])
        if not traces:
            print("⚠️  trace 데이터가 비어있습니다.")
            return pd.DataFrame()

        df = pd.DataFrame(traces)

        try:
            df["timestamp"] = pd.to_datetime(df["timestamp"])
        except:
            print("❌ timestamp 파싱 실패")
            return pd.DataFrame()

        # 시간 필터링
        if window_minutes is not None:
            cutoff = datetime.now() - timedelta(minutes=window_minutes)
            df = df[df["timestamp"] >= cutoff]

        if len(df) == 0:
            return pd.DataFrame()

        df["edge"] = df["source_service"] + "->" + df["target_service"]
        df = df[
            (df["source_service"] != "unknown") & (df["target_service"] != "unknown")
        ]

        # 엣지별 집계
        features_list = []

        for edge in df["edge"].unique():
            edge_df = df[df["edge"] == edge].copy()
            edge_df.set_index("timestamp", inplace=True)

            agg_df = edge_df.resample(aggregation_interval).agg(
                {
                    "duration_ms": ["mean", "std", "min", "max", "count"],
                    "is_error": "sum",
                }
            )

            agg_df.columns = [
                "latency_mean",
                "latency_std",
                "latency_min",
                "latency_max",
                "request_count",
                "error_count",
            ]
            agg_df.fillna(0, inplace=True)

            agg_df["error_rate"] = np.where(
                agg_df["request_count"] > 0,
                agg_df["error_count"] / agg_df["request_count"],
                0,
            )

            agg_df["throughput"] = agg_df["request_count"]

            agg_df["edge"] = edge
            agg_df.reset_index(inplace=True)

            features_list.append(agg_df)

        if not features_list:
            return pd.DataFrame()

        features = pd.concat(features_list, ignore_index=True)
        return features

    def create_sequences(self, features, seq_length=None):
        """
        시계열 시퀀스 생성

        Args:
            features: DataFrame with time series features
            seq_length: 시퀀스 길이

        Returns:
            sequences: (N, seq_length, num_features) numpy array
            edge_info: 각 시퀀스의 edge 정보
        """
        if seq_length is None:
            seq_length = self.seq_length

        if self.feature_names is None:
            self.feature_names = [
                "latency_mean",
                "latency_std",
                "latency_min",
                "latency_max",
                "error_rate",
                "throughput",
            ]

        sequences = []
        edge_info = []

        for edge in features["edge"].unique():
            edge_data = features[features["edge"] == edge].sort_values("timestamp")

            if len(edge_data) < seq_length:
                continue  # 데이터가 부족하면 스킵

            edge_features = edge_data[self.feature_names].values

            # Sliding window
            for i in range(len(edge_features) - seq_length + 1):
                seq = edge_features[i : i + seq_length]
                sequences.append(seq)
                edge_info.append(
                    {
                        "edge": edge,
                        "start_time": edge_data.iloc[i]["timestamp"],
                        "end_time": edge_data.iloc[i + seq_length - 1]["timestamp"],
                    }
                )

        return np.array(sequences), edge_info

    def normalize_sequences(self, sequences, fit=False):
        """시퀀스 정규화"""
        if fit:
            # 학습 시: mean, std 계산
            self.feature_mean = sequences.mean(axis=(0, 1))
            self.feature_std = sequences.std(axis=(0, 1)) + 1e-8

        # 정규화 적용
        normalized = (sequences - self.feature_mean) / self.feature_std
        return normalized

    def train(
        self,
        trace_file="microraca_traces.json",
        training_days=7,
        epochs=50,
        batch_size=32,
        learning_rate=0.001,
    ):
        """
        LSTM Autoencoder 학습

        Args:
            trace_file: 학습용 trace 파일
            training_days: 학습 기간 (일)
            epochs: 학습 에폭 수
            batch_size: 배치 크기
            learning_rate: 학습률
        """
        print("\n" + "=" * 60)
        print(f"🤖 LSTM Autoencoder 학습 시작")
        print("=" * 60)

        # Feature 추출
        features = self.parse_traces_to_timeseries(
            trace_file=trace_file,
            window_minutes=training_days * 24 * 60,
            aggregation_interval="5min",
        )

        if len(features) == 0:
            print("❌ 학습 데이터 없음")
            return False

        print(f"\n📊 학습 데이터:")
        print(f"   전체 샘플: {len(features)}개")
        print(f"   엣지 수: {features['edge'].nunique()}개")

        # 시퀀스 생성
        sequences, edge_info = self.create_sequences(features, self.seq_length)

        if len(sequences) == 0:
            print("❌ 시퀀스 생성 실패 (데이터 부족)")
            return False

        print(f"   생성된 시퀀스: {len(sequences)}개")
        print(f"   시퀀스 형태: {sequences.shape}")

        # 정규화
        sequences_normalized = self.normalize_sequences(sequences, fit=True)

        # 데이터셋 생성
        dataset = TimeSeriesDataset(sequences_normalized)
        dataloader = DataLoader(dataset, batch_size=batch_size, shuffle=True)

        # 모델 초기화
        input_dim = len(self.feature_names)
        self.model = LSTMAutoencoder(
            input_dim=input_dim, hidden_dim=self.hidden_dim, num_layers=self.num_layers
        ).to(self.device)

        # 손실 함수 & 옵티마이저
        criterion = nn.MSELoss()
        optimizer = torch.optim.Adam(self.model.parameters(), lr=learning_rate)

        # 학습 루프
        print(f"\n🔧 학습 중... (디바이스: {self.device})")

        self.model.train()
        for epoch in range(epochs):
            total_loss = 0

            for batch in dataloader:
                batch = batch.to(self.device)

                # Forward
                reconstructed = self.model(batch)
                loss = criterion(reconstructed, batch)

                # Backward
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()

                total_loss += loss.item()

            avg_loss = total_loss / len(dataloader)

            if (epoch + 1) % 10 == 0:
                print(f"   Epoch [{epoch+1}/{epochs}], Loss: {avg_loss:.6f}")

        # Threshold 계산 (학습 데이터의 재구성 오차 분포)
        self.model.eval()
        reconstruction_errors = []

        with torch.no_grad():
            for batch in dataloader:
                batch = batch.to(self.device)
                reconstructed = self.model(batch)

                # 샘플별 재구성 오차 (MSE)
                errors = torch.mean((batch - reconstructed) ** 2, dim=(1, 2))
                reconstruction_errors.extend(errors.cpu().numpy())

        reconstruction_errors = np.array(reconstruction_errors)

        # Threshold: 95 percentile
        self.threshold = np.percentile(reconstruction_errors, 95)

        print(f"\n✅ 학습 완료!")
        print(f"   재구성 오차 평균: {reconstruction_errors.mean():.6f}")
        print(f"   재구성 오차 표준편차: {reconstruction_errors.std():.6f}")
        print(f"   이상 탐지 임계값 (95%): {self.threshold:.6f}")

        # 모델 저장
        self._save_model()

        return True

    def detect_anomalies(self, trace_file="microraca_traces.json", window_minutes=DEF_WIN_MIN):
        """
        실시간 이상 탐지

        Args:
            trace_file: 분석할 trace 파일
            window_minutes: 분석 윈도우 (분) - 최소 seq_length * aggregation_interval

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
            aggregation_interval="5min",
        )

        if len(features) == 0:
            return [], 0

        # 시퀀스 생성
        sequences, edge_info = self.create_sequences(features, self.seq_length)

        if len(sequences) == 0:
            return [], 0

        # 정규화
        sequences_normalized = self.normalize_sequences(sequences, fit=False)

        # 예측
        self.model.eval()
        sequences_tensor = torch.FloatTensor(sequences_normalized).to(self.device)

        with torch.no_grad():
            reconstructed = self.model(sequences_tensor)

            # 재구성 오차 계산
            reconstruction_errors = (
                torch.mean((sequences_tensor - reconstructed) ** 2, dim=(1, 2))
                .cpu()
                .numpy()
            )

        # 엣지별 최신 시퀀스의 오차만 사용
        edge_latest = {}
        for idx, info in enumerate(edge_info):
            edge = info["edge"]
            if (
                edge not in edge_latest
                or info["end_time"] > edge_latest[edge]["end_time"]
            ):
                edge_latest[edge] = {
                    "error": reconstruction_errors[idx],
                    "end_time": info["end_time"],
                    "sequence": sequences[idx],
                }

        # 이상 판단
        anomalies = []
        normal_count = 0

        for edge, data in edge_latest.items():
            error = data["error"]
            seq = data["sequence"]

            if error > self.threshold:
                # 어떤 메트릭이 이상한지 분석
                reasons = []
                latest_metrics = seq[-1]  # 마지막 타임스텝

                latency_idx = self.feature_names.index("latency_mean")
                error_rate_idx = self.feature_names.index("error_rate")

                if latest_metrics[latency_idx] > 500:
                    reasons.append(
                        f"높은 레이턴시 ({latest_metrics[latency_idx]:.1f}ms)"
                    )

                if latest_metrics[error_rate_idx] > 0.1:
                    reasons.append(
                        f"높은 에러율 ({latest_metrics[error_rate_idx]*100:.1f}%)"
                    )

                if not reasons:
                    reasons.append("시계열 패턴 이상")

                # 심각도
                error_ratio = error / self.threshold
                if error_ratio > 2.0:
                    severity = "high"
                elif error_ratio > 1.5:
                    severity = "medium"
                else:
                    severity = "low"

                anomalies.append(
                    {
                        "edge": edge,
                        "reconstruction_error": error,
                        "threshold": self.threshold,
                        "error_ratio": error_ratio,
                        "current_latency": latest_metrics[latency_idx],
                        "current_error_rate": latest_metrics[error_rate_idx],
                        "reasons": reasons,
                        "severity": severity,
                    }
                )
            else:
                normal_count += 1

        return anomalies, normal_count

    def run_analysis(self, trace_file="microraca_traces.json", window_minutes=DEF_WIN_MIN):
        """전체 분석 실행"""
        print("\n" + "=" * 60)
        print(
            f"🤖 LSTM 기반 이상 탐지 분석 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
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
        print(f"   시퀀스 길이: {self.seq_length} 타임스텝")
        print(f"   분석 대상 엣지: {total_edges}개")

        if total_edges == 0:
            print(f"\n⚠️  데이터 부족 (최소 {self.seq_length * 5}분 필요)")
            return {"status": "insufficient_data"}

        # 결과 출력
        print(f"\n📈 분석 결과:")
        print(f"   정상: {normal_count}개")
        print(f"   이상: {len(anomalies)}개")
        print(f"   이상 탐지 임계값: {self.threshold:.6f}")

        if len(anomalies) == 0:
            print("\n✅ 모든 서비스 정상 동작 중")
            return {
                "status": "normal",
                "normal_count": normal_count,
                "total_edges": total_edges,
            }

        # 이상 상세 출력
        print(f"\n🚨 이상 탐지됨!")
        print("=" * 60)

        severity_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}

        for i, anomaly in enumerate(
            sorted(anomalies, key=lambda x: x["reconstruction_error"], reverse=True), 1
        ):
            emoji = severity_emoji.get(anomaly["severity"], "⚪")

            print(f"\n{emoji} [{i}] {anomaly['edge']}")
            print(f"    심각도: {anomaly['severity'].upper()}")
            print(f"    재구성 오차: {anomaly['reconstruction_error']:.6f}")
            print(f"    임계값 대비: {anomaly['error_ratio']:.2f}x")
            print(f"    이유: {', '.join(anomaly['reasons'])}")
            print(f"    현재 레이턴시: {anomaly['current_latency']:.2f}ms")
            print(f"    현재 에러율: {anomaly['current_error_rate']*100:.1f}%")

        return {
            "status": "anomaly",
            "anomalies": anomalies,
            "normal_count": normal_count,
            "total_edges": total_edges,
        }


# 사용 예제
if __name__ == "__main__":
    detector = LSTMAnomalyDetector(
        model_file="lstm_anomaly_model.pkl",
        seq_length=12,  # 12개 타임스텝 (1시간 with 5min interval)
        hidden_dim=64,
        num_layers=2,
    )

    # 1단계: 모델 학습 (정상 기간 데이터로 한 번만)
    # detector.train(
    #     trace_file="microraca_traces.json",
    #     training_days=7,
    #     epochs=50,
    #     batch_size=32
    # )

    # 2단계: 실시간 이상 탐지
    results = detector.run_analysis(
        trace_file="microraca_traces.json",
        window_minutes=DEF_WIN_MIN,  # 최소 seq_length * 5분 필요
    )

    # 결과 활용
    if results["status"] == "anomaly":
        print(f"\n⚠️  총 {len(results['anomalies'])}개 이상 탐지")
    elif results["status"] == "normal":
        print("\n✅ 시스템 정상")
    elif results["status"] == "no_model":
        print("\n🔧 모델 학습 필요")
