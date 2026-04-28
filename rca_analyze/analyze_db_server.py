#!/usr/bin/env python3
"""
실제 DB 서버 데이터를 사용한 RCA 분석 (개선 버전)
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import sys
from pathlib import Path

# server_rca_complete.py에서 클래스 임포트
# sys.path.append('/home/claude')

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))
from server_rca_complete import GrangerRCA


def load_and_prepare_data(csv_path):
    """CSV 데이터 로드 및 전처리"""
    print("\n" + "="*60)
    print("1. 데이터 로드 및 전처리")
    print("="*60)
    
    df = pd.read_csv(csv_path)
    print(f"✓ 원본 데이터: {len(df)}행 × {len(df.columns)}열")
    
    # 기본 정보
    print(f"✓ 서버: {df['_agentname'].iloc[0]}")
    print(f"✓ 기간: {df['date'].min()} ~ {df['date'].max()}")
    print(f"✓ 이상: {df['label'].sum()}개 ({df['label'].sum()/len(df)*100:.2f}%)")
    
    # 날짜 파싱
    df['datetime'] = pd.to_datetime(df['date'])
    df = df.sort_values('datetime').reset_index(drop=True)
    
    # 이상 인덱스
    anomaly_indices = df[df['label'] == 1].index.tolist()
    
    # 메트릭만 추출
    exclude_cols = ['date', '_agentname', 'label', 'datetime']
    metric_cols = [col for col in df.columns if col not in exclude_cols]
    
    data = df[metric_cols].copy()
    
    # 데이터 정제
    data = data.replace([np.inf, -np.inf], np.nan)
    data = data.fillna(method='ffill').fillna(0)
    
    # 상수 컬럼 제거
    constant_cols = data.columns[data.std() == 0].tolist()
    if constant_cols:
        print(f"✓ 상수 컬럼 제거: {len(constant_cols)}개")
        data = data.drop(columns=constant_cols)
    
    print(f"✓ 최종 메트릭: {len(data.columns)}개")
    
    return data, anomaly_indices, df['datetime']


def select_important_metrics(data, n_metrics=15):
    """중요 메트릭 선택"""
    print("\n" + "="*60)
    print("2. 핵심 메트릭 선택")
    print("="*60)
    
    # 변동 계수(CV) 계산
    cv = data.std() / (data.mean().abs() + 1e-10)
    cv = cv.sort_values(ascending=False)
    
    selected = cv.head(n_metrics).index.tolist()
    
    print(f"✓ 변동성 기반 상위 {n_metrics}개 선택:\n")
    for i, col in enumerate(selected, 1):
        print(f"  {i:2d}. {col:35s} CV={cv[col]:.2f}")
    
    return data[selected], selected


def run_granger_analysis(data, anomaly_indices, max_lag=10):
    """Granger-RCA 분석"""
    print("\n" + "="*60)
    print("3. Granger-RCA 분석")
    print("="*60)
    
    # 정상 데이터로 학습
    normal_mask = np.ones(len(data), dtype=bool)
    normal_mask[anomaly_indices] = False
    train_data = data[normal_mask].iloc[:1000]
    
    print(f"✓ 학습 데이터: {len(train_data)}개")
    print(f"✓ 최대 Lag: {max_lag}")
    print("\nGranger Causality 학습 중...")
    
    grca = GrangerRCA(max_lag=max_lag, significance=0.05)
    grca.learn_structure(train_data)
    
    # 결과
    n_sig = (grca.causality_matrix > 1.3).sum().sum()
    print(f"✓ 완료: {n_sig}개 유의한 인과관계")
    
    # Top 인과관계
    print("\n강한 Granger Causality (Top 10):")
    causes = []
    for i, row in enumerate(grca.causality_matrix.index):
        for j, col in enumerate(grca.causality_matrix.columns):
            if i != j and grca.causality_matrix.iloc[i, j] > 0:
                causes.append((row, col, grca.causality_matrix.iloc[i, j]))
    
    causes.sort(key=lambda x: x[2], reverse=True)
    for i, (cause, effect, strength) in enumerate(causes[:10], 1):
        print(f"  {i:2d}. {cause:25s} → {effect:25s} ({strength:.2f})")
    
    return grca


def analyze_anomaly_groups(data, anomaly_indices, datetime_series, grca, top_k=5):
    """이상 그룹 분석"""
    print("\n" + "="*60)
    print("4. 이상 시점 근본 원인 분석")
    print("="*60)
    
    # 이상 그룹화
    groups = []
    if len(anomaly_indices) > 0:
        current = [anomaly_indices[0]]
        for i in range(1, len(anomaly_indices)):
            if anomaly_indices[i] - anomaly_indices[i-1] <= 3:
                current.append(anomaly_indices[i])
            else:
                groups.append(current)
                current = [anomaly_indices[i]]
        groups.append(current)
    
    print(f"✓ 이상 그룹: {len(groups)}개")
    print(f"✓ 분석 대상: 처음 5개 그룹\n")
    
    results = []
    
    for idx, group in enumerate(groups[:5], 1):
        print(f"\n{'='*60}")
        print(f"이상 그룹 #{idx}")
        print(f"{'='*60}")
        
        start, end = group[0], group[-1]
        print(f"시간: {datetime_series.iloc[start]} ~ {datetime_series.iloc[end]}")
        print(f"지속: {len(group)}분")
        
        # 타겟 선택 (가장 변동이 큰 변수)
        if start > 10:
            normal_mean = data.iloc[max(0, start-100):start].mean()
            normal_std = data.iloc[max(0, start-100):start].std()
            anomaly_mean = data.iloc[group].mean()
            
            z = ((anomaly_mean - normal_mean) / (normal_std + 1e-10)).abs()
            target = z.idxmax()
            
            print(f"타겟: {target} (Z-score: {z[target]:.2f})")
            
            # Granger-RCA
            try:
                causes = grca.find_root_causes_temporal(
                    data, (start, end), target, top_k=top_k
                )
                
                print("\n[근본 원인]")
                if causes:
                    for i, (var, score, lag) in enumerate(causes, 1):
                        print(f"  {i}. {var:30s} 점수={score:.4f}, lag={lag}")
                        
                    results.append({
                        'group': idx,
                        'start': start,
                        'end': end,
                        'target': target,
                        'top_cause': causes[0][0] if causes else None,
                        'top_score': causes[0][1] if causes else 0
                    })
                else:
                    print("  없음")
            except Exception as e:
                print(f"  오류: {e}")
    
    return results, groups


def visualize_results(data, anomaly_indices, datetime_series, grca, 
                      selected_cols, output_dir='outputs'):
    """결과 시각화"""
    print("\n" + "="*60)
    print("5. 결과 시각화")
    print("="*60)
    
    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True)
    
    # 1. Granger Causality Matrix
    print("✓ Granger Causality Matrix 생성 중...")
    fig, ax = plt.subplots(figsize=(14, 12))
    
    sns.heatmap(
        grca.causality_matrix,
        annot=True,
        fmt='.1f',
        cmap='YlOrRd',
        cbar_kws={'label': 'Causality Strength (-log10 p-value)'},
        ax=ax,
        vmin=0,
        vmax=10
    )
    
    ax.set_title('Granger Causality Matrix\n(Row → Column)', fontsize=14, pad=20)
    ax.set_xlabel('Effect Variable', fontsize=12)
    ax.set_ylabel('Cause Variable', fontsize=12)
    
    plt.xticks(rotation=45, ha='right')
    plt.yticks(rotation=0)
    plt.tight_layout()
    
    output_file = output_dir / 'granger_causality_matrix.png'
    plt.savefig(output_file, dpi=150, bbox_inches='tight')
    print(f"  저장: {output_file}")
    plt.close()
    
    # 2. 시계열 + 이상 표시
    print("✓ 시계열 그래프 생성 중...")
    fig, axes = plt.subplots(4, 1, figsize=(16, 12))
    
    # 상위 4개 변동성 큰 메트릭
    top_4 = selected_cols[:4]
    
    for i, metric in enumerate(top_4):
        ax = axes[i]
        
        # 시계열 플롯
        ax.plot(datetime_series, data[metric], label=metric, alpha=0.7, linewidth=1)
        
        # 이상 시점 표시
        anomaly_times = datetime_series.iloc[anomaly_indices]
        anomaly_values = data[metric].iloc[anomaly_indices]
        ax.scatter(anomaly_times, anomaly_values, color='red', s=20, 
                   alpha=0.5, label='Anomaly', zorder=5)
        
        ax.set_ylabel(metric, fontsize=10)
        ax.legend(loc='upper right')
        ax.grid(True, alpha=0.3)
        
        if i == 0:
            ax.set_title('Time Series with Anomalies', fontsize=14, pad=10)
        if i < 3:
            ax.set_xticklabels([])
    
    axes[-1].set_xlabel('Time', fontsize=12)
    plt.tight_layout()
    
    output_file = output_dir / 'timeseries_with_anomalies.png'
    plt.savefig(output_file, dpi=150, bbox_inches='tight')
    print(f"  저장: {output_file}")
    plt.close()
    
    # 3. 이상 분포
    print("✓ 이상 분포 그래프 생성 중...")
    fig, axes = plt.subplots(2, 1, figsize=(16, 8))
    
    # 시간대별 이상 빈도
    anomaly_hours = datetime_series.iloc[anomaly_indices].dt.hour
    ax = axes[0]
    ax.hist(anomaly_hours, bins=24, edgecolor='black', alpha=0.7)
    ax.set_xlabel('Hour of Day', fontsize=12)
    ax.set_ylabel('Anomaly Count', fontsize=12)
    ax.set_title('Anomaly Distribution by Hour', fontsize=14)
    ax.grid(True, alpha=0.3)
    
    # 요일별 이상 빈도
    anomaly_days = datetime_series.iloc[anomaly_indices].dt.dayofweek
    ax = axes[1]
    ax.hist(anomaly_days, bins=7, edgecolor='black', alpha=0.7)
    ax.set_xlabel('Day of Week (0=Mon, 6=Sun)', fontsize=12)
    ax.set_ylabel('Anomaly Count', fontsize=12)
    ax.set_title('Anomaly Distribution by Day of Week', fontsize=14)
    ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    
    output_file = output_dir / 'anomaly_distribution.png'
    plt.savefig(output_file, dpi=150, bbox_inches='tight')
    print(f"  저장: {output_file}")
    plt.close()
    
    print(f"\n✓ 모든 그래프 저장: {output_dir}/")


def generate_report(data, anomaly_indices, datetime_series, results, 
                    output_dir='outputs'):
    """분석 리포트 생성"""
    print("\n" + "="*60)
    print("6. 분석 리포트 생성")
    print("="*60)
    
    output_dir = Path(output_dir)
    report_file = output_dir / 'rca_report.txt'
    
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write("="*70 + "\n")
        f.write("DB 서버 근본 원인 분석(RCA) 리포트\n")
        f.write("="*70 + "\n\n")
        
        # 1. 데이터 개요
        f.write("1. 데이터 개요\n")
        f.write("-"*70 + "\n")
        f.write(f"분석 기간: {datetime_series.min()} ~ {datetime_series.max()}\n")
        f.write(f"총 데이터 포인트: {len(data):,}개\n")
        f.write(f"이상 탐지: {len(anomaly_indices)}개 ({len(anomaly_indices)/len(data)*100:.2f}%)\n")
        f.write(f"메트릭 수: {len(data.columns)}개\n\n")
        
        # 2. 이상 요약
        f.write("2. 이상 패턴 분석\n")
        f.write("-"*70 + "\n")
        
        if len(anomaly_indices) > 0:
            anomaly_dt = datetime_series.iloc[anomaly_indices]
            
            f.write(f"최초 이상: {anomaly_dt.min()}\n")
            f.write(f"최근 이상: {anomaly_dt.max()}\n")
            
            # 시간대 분석
            hour_dist = anomaly_dt.dt.hour.value_counts().sort_index()
            peak_hour = hour_dist.idxmax()
            f.write(f"최다 발생 시간: {peak_hour}시 ({hour_dist[peak_hour]}건)\n")
            
            # 요일 분석
            day_dist = anomaly_dt.dt.dayofweek.value_counts().sort_index()
            days = ['월', '화', '수', '목', '금', '토', '일']
            peak_day = day_dist.idxmax()
            f.write(f"최다 발생 요일: {days[peak_day]}요일 ({day_dist[peak_day]}건)\n\n")
        
        # 3. 근본 원인 분석
        f.write("3. 주요 이상 그룹 근본 원인\n")
        f.write("-"*70 + "\n")
        
        for result in results:
            f.write(f"\n그룹 #{result['group']}\n")
            f.write(f"  시간: {datetime_series.iloc[result['start']]}\n")
            f.write(f"  타겟: {result['target']}\n")
            if result['top_cause']:
                f.write(f"  근본 원인: {result['top_cause']}\n")
                f.write(f"  RCA 점수: {result['top_score']:.4f}\n")
        
        f.write("\n" + "="*70 + "\n")
        f.write("리포트 종료\n")
        f.write("="*70 + "\n")
    
    print(f"✓ 리포트 저장: {report_file}")


def main():
    """메인 실행"""
    print("\n" + "="*70)
    print("실제 DB 서버 데이터 RCA 분석")
    print("="*70)
    
    # 경로
    csv_path = '/data/db_linux_nonPeak_merged_2025-05-27_10-51-17-056518_0900.csv'
    output_dir = Path('outputs')
    output_dir.mkdir(exist_ok=True)
    
    # 1. 데이터 로드
    data, anomaly_indices, datetime_series = load_and_prepare_data(csv_path)
    
    # 2. 메트릭 선택
    selected_data, selected_cols = select_important_metrics(data, n_metrics=15)
    
    # 3. Granger-RCA
    grca = run_granger_analysis(selected_data, anomaly_indices, max_lag=10)
    
    # 4. 이상 분석
    results, groups = analyze_anomaly_groups(
        selected_data, anomaly_indices, datetime_series, grca, top_k=5
    )
    
    # 5. 시각화
    visualize_results(
        selected_data, anomaly_indices, datetime_series, 
        grca, selected_cols, output_dir
    )
    
    # 6. 리포트
    generate_report(
        selected_data, anomaly_indices, datetime_series,
        results, output_dir
    )
    
    print("\n" + "="*70)
    print("분석 완료!")
    print(f"결과 저장: {output_dir.resolve()}/")
    print("="*70 + "\n")
    
    return selected_data, anomaly_indices, grca


if __name__ == "__main__":
    data, anomaly_indices, grca = main()
