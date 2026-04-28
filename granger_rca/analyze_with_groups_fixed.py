#!/usr/bin/env python3
"""
Windows용 완전 독립 실행형 DB 서버 RCA 분석 + 이상 그룹별 상세 분석
(Timezone 에러 수정 버전)
"""

import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.patches import Rectangle
from statsmodels.tsa.stattools import grangercausalitytests

warnings.filterwarnings('ignore')

# 한글 폰트 설정 (Windows)
plt.rcParams['font.family'] = 'Malgun Gothic'
plt.rcParams['axes.unicode_minus'] = False

# openpyxl 사용 가능 여부 확인
try:
    import openpyxl
    EXCEL_AVAILABLE = True
    print("✓ openpyxl 사용 가능 - Excel 파일 생성됨")
except ImportError:
    EXCEL_AVAILABLE = False
    print("⚠️ openpyxl 없음 - Excel 생성 건너뜀 (TXT만 생성)")


# ============================================================
# Granger-RCA 클래스
# ============================================================
class GrangerRCA:
    """Granger Causality 기반 근본 원인 분석"""
    
    def __init__(self, max_lag=10, significance=0.05):
        self.max_lag = max_lag
        self.significance = significance
        self.causality_matrix = None
        self.variables = None
    
    def learn_structure(self, data):
        """Granger Causality 학습"""
        self.variables = data.columns.tolist()
        
        self.causality_matrix = pd.DataFrame(
            0.0,
            index=self.variables,
            columns=self.variables
        )
        
        print(f"Granger Causality 분석 중... (최대 lag={self.max_lag})")
        
        for i, cause_var in enumerate(self.variables):
            for j, effect_var in enumerate(self.variables):
                if i == j:
                    continue
                
                try:
                    test_data = data[[effect_var, cause_var]].dropna()
                    
                    if len(test_data) < 2 * self.max_lag + 10:
                        continue
                    
                    gc_result = grangercausalitytests(
                        test_data,
                        maxlag=self.max_lag,
                        verbose=False
                    )
                    
                    min_p_value = 1.0
                    for lag in range(1, self.max_lag + 1):
                        p_value = gc_result[lag][0]['ssr_ftest'][1]
                        if p_value < min_p_value:
                            min_p_value = p_value
                    
                    if min_p_value < self.significance:
                        strength = -np.log10(min_p_value + 1e-10)
                        self.causality_matrix.loc[cause_var, effect_var] = strength
                
                except Exception:
                    continue
        
        n_significant = (self.causality_matrix > 1.3).sum().sum()
        print(f"유의한 인과관계 {n_significant}개 발견")
        
        return self
    
    def find_root_causes_temporal(self, data, anomaly_window, target_var, top_k=5):
        """시간 지연을 고려한 근본 원인 분석"""
        start_idx, end_idx = anomaly_window
        
        if start_idx < self.max_lag:
            start_idx = self.max_lag
        
        normal_data = data.iloc[max(0, start_idx - 100):start_idx]
        normal_stats = {
            var: {
                'mean': normal_data[var].mean(),
                'std': normal_data[var].std()
            }
            for var in self.variables
        }
        
        rca_scores = {}
        
        for cause_var in self.variables:
            if cause_var == target_var:
                continue
            
            granger_strength = self.causality_matrix.loc[cause_var, target_var]
            
            if granger_strength == 0:
                continue
            
            max_deviation = 0
            best_lag = 0
            
            for lag in range(1, min(self.max_lag + 1, start_idx)):
                value = data.iloc[start_idx - lag][cause_var]
                mean = normal_stats[cause_var]['mean']
                std = normal_stats[cause_var]['std']
                
                if std > 0:
                    deviation = abs((value - mean) / std)
                    if deviation > max_deviation:
                        max_deviation = deviation
                        best_lag = lag
            
            rca_score = max_deviation * granger_strength
            rca_scores[cause_var] = (rca_score, best_lag)
        
        sorted_causes = sorted(
            rca_scores.items(),
            key=lambda x: x[1][0],
            reverse=True
        )[:top_k]
        
        result = [(var, score, lag) for var, (score, lag) in sorted_causes]
        
        return result


# ============================================================
# Timezone 제거 헬퍼 함수
# ============================================================
def remove_timezone(dt):
    """
    Timestamp에서 timezone 제거
    Excel은 timezone을 지원하지 않음
    """
    if dt is None:
        return None
    
    # pandas Timestamp인 경우
    if hasattr(dt, 'tz_localize'):
        if dt.tzinfo is not None:
            return dt.tz_localize(None)
        return dt
    
    # Python datetime인 경우
    if hasattr(dt, 'replace') and dt.tzinfo is not None:
        return dt.replace(tzinfo=None)
    
    return dt


# ============================================================
# 이상 그룹 분석 함수들
# ============================================================
def group_consecutive_anomalies(anomaly_indices, max_gap=3):
    """연속된 이상을 그룹으로 묶기"""
    if len(anomaly_indices) == 0:
        return []
    
    groups = []
    current_group = [anomaly_indices[0]]
    
    for i in range(1, len(anomaly_indices)):
        gap = anomaly_indices[i] - anomaly_indices[i-1]
        
        if gap <= max_gap:
            current_group.append(anomaly_indices[i])
        else:
            groups.append(current_group)
            current_group = [anomaly_indices[i]]
    
    groups.append(current_group)
    
    return groups


def create_anomaly_group_visualization(
    group_idx, group_indices, data, datetime_series,
    target_var, causes, normal_stats, window_start, window_end
):
    """이상 그룹 시각화"""
    fig = plt.figure(figsize=(18, 12))
    gs = fig.add_gridspec(4, 2, hspace=0.3, wspace=0.3)
    
    start_idx = group_indices[0]
    end_idx = group_indices[-1]
    
    window_data = data.iloc[window_start:window_end]
    window_time = datetime_series.iloc[window_start:window_end]
    
    # 1. 타겟 변수 시계열
    ax1 = fig.add_subplot(gs[0, :])
    
    ax1.plot(window_time, window_data[target_var], 
             linewidth=2, label=target_var, color='#2E86AB')
    
    mean = normal_stats[target_var]['mean']
    std = normal_stats[target_var]['std']
    
    ax1.axhline(mean, color='green', linestyle='--', alpha=0.5, label='정상 평균')
    ax1.axhline(mean + 2*std, color='orange', linestyle=':', alpha=0.5, label='±2σ')
    ax1.axhline(mean - 2*std, color='orange', linestyle=':', alpha=0.5)
    
    anomaly_time = datetime_series.iloc[group_indices]
    anomaly_values = data.iloc[group_indices][target_var]
    ax1.scatter(anomaly_time, anomaly_values, 
                color='red', s=100, zorder=5, label='이상 시점', marker='x')
    
    ax1.axvspan(
        datetime_series.iloc[start_idx],
        datetime_series.iloc[end_idx],
        alpha=0.2, color='red', label='이상 구간'
    )
    
    ax1.set_title(
        f'이상 그룹 #{group_idx}: {target_var} 시계열\n'
        f'{datetime_series.iloc[start_idx]} ~ {datetime_series.iloc[end_idx]}',
        fontsize=14, fontweight='bold', pad=10
    )
    ax1.set_ylabel(target_var, fontsize=11)
    ax1.legend(loc='upper left', fontsize=9)
    ax1.grid(True, alpha=0.3)
    
    # 2-4. 상위 3개 근본 원인 시계열
    top_causes = causes[:3] if len(causes) >= 3 else causes
    
    for i, (cause_var, score, lag) in enumerate(top_causes):
        ax = fig.add_subplot(gs[i+1, 0])
        
        ax.plot(window_time, window_data[cause_var], 
                linewidth=1.5, label=cause_var, color='#A23B72')
        
        mean = normal_stats[cause_var]['mean']
        std = normal_stats[cause_var]['std']
        ax.axhline(mean, color='green', linestyle='--', alpha=0.3)
        ax.axhline(mean + 2*std, color='orange', linestyle=':', alpha=0.3)
        ax.axhline(mean - 2*std, color='orange', linestyle=':', alpha=0.3)
        
        ax.axvspan(
            datetime_series.iloc[start_idx],
            datetime_series.iloc[end_idx],
            alpha=0.15, color='red'
        )
        
        if lag > 0 and start_idx - lag >= 0:
            lag_time = datetime_series.iloc[start_idx - lag]
            ax.axvline(lag_time, color='purple', linestyle='--', 
                      alpha=0.5, label=f'Lag={lag}분 전')
        
        ax.set_title(
            f'#{i+1} 근본 원인: {cause_var} (점수={score:.2f}, lag={lag})',
            fontsize=11, fontweight='bold'
        )
        ax.set_ylabel(cause_var, fontsize=9)
        ax.legend(loc='upper left', fontsize=8)
        ax.grid(True, alpha=0.3)
        
        if i < 2:
            ax.set_xticklabels([])
    
    # 5. 메트릭별 변화량
    ax5 = fig.add_subplot(gs[1:3, 1])
    
    changes = {}
    for col in data.columns:
        mean = normal_stats[col]['mean']
        std = normal_stats[col]['std']
        anom_mean = data.iloc[group_indices][col].mean()
        
        if std > 0:
            changes[col] = (anom_mean - mean) / std
        else:
            changes[col] = 0
    
    sorted_changes = sorted(changes.items(), key=lambda x: abs(x[1]), reverse=True)[:10]
    
    metrics = [item[0] for item in sorted_changes]
    values = [item[1] for item in sorted_changes]
    colors = ['red' if v > 0 else 'blue' for v in values]
    
    bars = ax5.barh(range(len(metrics)), values, color=colors, alpha=0.7)
    ax5.set_yticks(range(len(metrics)))
    ax5.set_yticklabels(metrics, fontsize=9)
    ax5.set_xlabel('정규화된 변화량 (σ)', fontsize=10)
    ax5.set_title('메트릭별 변화량 (Top 10)', fontsize=11, fontweight='bold')
    ax5.axvline(0, color='black', linewidth=0.8)
    ax5.grid(True, alpha=0.3, axis='x')
    
    for i, (bar, val) in enumerate(zip(bars, values)):
        ax5.text(val, i, f' {val:.2f}', 
                va='center', fontsize=8,
                ha='left' if val > 0 else 'right')
    
    # 6. 인과관계 표
    ax6 = fig.add_subplot(gs[3, 1])
    ax6.axis('off')
    
    if causes:
        table_data = []
        for i, (cause_var, score, lag) in enumerate(causes, 1):
            table_data.append([
                f'{i}',
                cause_var[:25],
                f'{score:.2f}',
                f'{lag}분'
            ])
        
        table = ax6.table(
            cellText=table_data,
            colLabels=['순위', '근본 원인', 'RCA 점수', '시간 지연'],
            cellLoc='left',
            loc='center',
            colWidths=[0.1, 0.5, 0.2, 0.2]
        )
        
        table.auto_set_font_size(False)
        table.set_fontsize(9)
        table.scale(1, 2)
        
        for i in range(4):
            table[(0, i)].set_facecolor('#4472C4')
            table[(0, i)].set_text_props(weight='bold', color='white')
        
        for i in range(1, len(table_data) + 1):
            for j in range(4):
                if i % 2 == 0:
                    table[(i, j)].set_facecolor('#F0F0F0')
    else:
        ax6.text(0.5, 0.5, '근본 원인을 찾지 못했습니다.',
                ha='center', va='center', fontsize=11,
                transform=ax6.transAxes)
    
    ax6.set_title('근본 원인 상세', fontsize=11, fontweight='bold', pad=10)
    
    fig.suptitle(
        f'이상 그룹 #{group_idx} 상세 분석 리포트',
        fontsize=16, fontweight='bold', y=0.98
    )
    
    return fig


def analyze_single_anomaly_group(
    group_idx, group_indices, data, datetime_series, grca, 
    output_dir, context_window=50
):
    """단일 이상 그룹 상세 분석"""
    
    start_idx = group_indices[0]
    end_idx = group_indices[-1]
    duration = len(group_indices)
    
    start_time = datetime_series.iloc[start_idx]
    end_time = datetime_series.iloc[end_idx]
    
    # 분석 윈도우
    window_start = max(0, start_idx - context_window)
    window_end = min(len(data), end_idx + context_window)
    
    # 정상 구간
    normal_start = max(0, start_idx - 100)
    normal_end = start_idx
    
    if normal_end <= normal_start:
        return None
    
    normal_data = data.iloc[normal_start:normal_end]
    normal_stats = {
        col: {
            'mean': normal_data[col].mean(),
            'std': normal_data[col].std()
        }
        for col in data.columns
    }
    
    # 타겟 변수 선택
    anomaly_data = data.iloc[group_indices]
    z_scores = {}
    for col in data.columns:
        mean = normal_stats[col]['mean']
        std = normal_stats[col]['std']
        if std > 0:
            anom_mean = anomaly_data[col].mean()
            z_scores[col] = abs((anom_mean - mean) / std)
        else:
            z_scores[col] = 0
    
    target_var = max(z_scores, key=z_scores.get)
    target_z = z_scores[target_var]
    
    # 근본 원인 분석
    try:
        causes = grca.find_root_causes_temporal(
            data, (start_idx, end_idx), target_var, top_k=5
        )
    except Exception:
        causes = []
    
    # 시각화
    fig = create_anomaly_group_visualization(
        group_idx=group_idx,
        group_indices=group_indices,
        data=data,
        datetime_series=datetime_series,
        target_var=target_var,
        causes=causes,
        normal_stats=normal_stats,
        window_start=window_start,
        window_end=window_end
    )
    
    # 저장
    output_path = Path(output_dir) / f'anomaly_group_{group_idx:03d}.png'
    fig.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    
    result = {
        'group_idx': group_idx,
        'start_time': start_time,
        'end_time': end_time,
        'duration': duration,
        'start_idx': start_idx,
        'end_idx': end_idx,
        'target_var': target_var,
        'target_z_score': target_z,
        'causes': causes,
        'output_file': output_path.name
    }
    
    return result


def analyze_all_anomaly_groups(
    data, anomaly_indices, datetime_series, grca,
    output_dir, max_gap=3, context_window=50
):
    """모든 이상 그룹 분석"""
    print("\n" + "="*70)
    print("이상 그룹별 상세 분석")
    print("="*70)
    
    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True, parents=True)
    
    # 그룹화
    groups = group_consecutive_anomalies(anomaly_indices, max_gap=max_gap)
    
    print(f"\n✓ 총 {len(groups)}개 이상 그룹 발견")
    print(f"✓ 연속 이상 간격: {max_gap}분 이내")
    
    print("\n[이상 그룹 목록]")
    for i, group in enumerate(groups, 1):
        duration = len(group)
        start_time = datetime_series.iloc[group[0]]
        print(f"  그룹 #{i:3d}: {start_time} ({duration}분)")
    
    # 각 그룹 분석
    print(f"\n[상세 분석 시작...]")
    results = []
    
    for i, group in enumerate(groups, 1):
        print(f"\n그룹 #{i}/{len(groups)} 분석 중...", end=' ')
        
        try:
            result = analyze_single_anomaly_group(
                group_idx=i,
                group_indices=group,
                data=data,
                datetime_series=datetime_series,
                grca=grca,
                output_dir=output_dir,
                context_window=context_window
            )
            
            if result:
                results.append(result)
                print(f"✓ {result['output_file']}")
        
        except Exception as e:
            print(f"✗ 실패: {e}")
            continue
    
    print(f"\n{'='*70}")
    print(f"분석 완료: {len(results)}/{len(groups)}개 그룹")
    print(f"결과 저장: {output_dir.resolve()}/")
    print("="*70)
    
    # 요약 리포트
    create_summary_files(results, groups, datetime_series, output_dir)
    
    return results, groups


def create_summary_files(results, groups, datetime_series, output_dir):
    """요약 파일 생성 (TXT + Excel)"""
    
    # TXT 리포트
    report_path = output_dir / 'anomaly_groups_summary.txt'
    
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("="*70 + "\n")
        f.write("이상 그룹 분석 요약 리포트\n")
        f.write("="*70 + "\n\n")
        
        f.write(f"총 이상 그룹: {len(groups)}개\n")
        f.write(f"분석 성공: {len(results)}개\n\n")
        
        for result in results:
            f.write(f"그룹 #{result['group_idx']}\n")
            f.write("-"*70 + "\n")
            f.write(f"  시작: {result['start_time']}\n")
            f.write(f"  종료: {result['end_time']}\n")
            f.write(f"  지속: {result['duration']}분\n")
            f.write(f"  타겟: {result['target_var']} (Z={result['target_z_score']:.2f})\n")
            f.write(f"  그래프: {result['output_file']}\n")
            
            f.write(f"\n  근본 원인:\n")
            if result['causes']:
                for i, (var, score, lag) in enumerate(result['causes'], 1):
                    f.write(f"    {i}. {var:30s} 점수={score:.4f}, lag={lag}분\n")
            else:
                f.write("    없음\n")
            
            f.write("\n")
    
    print(f"✓ TXT 리포트: {report_path.name}")
    
    # Excel 요약 (openpyxl이 있을 때만)
    if EXCEL_AVAILABLE and results:
        try:
            excel_path = output_dir / 'anomaly_groups_summary.xlsx'
            
            summary_data = []
            for result in results:
                # ⭐ Timezone 제거 (Excel 호환)
                start_time_no_tz = remove_timezone(result['start_time'])
                end_time_no_tz = remove_timezone(result['end_time'])
                
                summary_data.append({
                    '그룹': result['group_idx'],
                    '시작시간': start_time_no_tz,
                    '종료시간': end_time_no_tz,
                    '지속(분)': result['duration'],
                    '타겟변수': result['target_var'],
                    'Z-score': round(result['target_z_score'], 2),
                    '근본원인1': result['causes'][0][0] if len(result['causes']) > 0 else '',
                    'RCA점수1': round(result['causes'][0][1], 2) if len(result['causes']) > 0 else 0,
                    'Lag1': result['causes'][0][2] if len(result['causes']) > 0 else 0,
                    '근본원인2': result['causes'][1][0] if len(result['causes']) > 1 else '',
                    'RCA점수2': round(result['causes'][1][1], 2) if len(result['causes']) > 1 else 0,
                    '그래프파일': result['output_file']
                })
            
            df = pd.DataFrame(summary_data)
            
            with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='이상그룹요약', index=False)
                
                worksheet = writer.sheets['이상그룹요약']
                worksheet.auto_filter.ref = worksheet.dimensions
            
            print(f"✓ Excel 요약: {excel_path.name}")
        except Exception as e:
            print(f"⚠️ Excel 생성 실패: {e}")
            print("   (TXT 파일은 정상 생성됨)")


# ============================================================
# 기존 함수들
# ============================================================
def load_and_prepare_data(csv_path):
    """CSV 데이터 로드 및 전처리"""
    print("\n" + "="*60)
    print("1. 데이터 로드 및 전처리")
    print("="*60)
    
    df = pd.read_csv(csv_path)
    print(f"✓ 원본 데이터: {len(df)}행 × {len(df.columns)}열")
    print(f"✓ 서버: {df['_agentname'].iloc[0]}")
    print(f"✓ 기간: {df['date'].min()} ~ {df['date'].max()}")
    print(f"✓ 이상: {df['label'].sum()}개 ({df['label'].sum()/len(df)*100:.2f}%)")
    
    df['datetime'] = pd.to_datetime(df['date'])
    df = df.sort_values('datetime').reset_index(drop=True)
    
    anomaly_indices = df[df['label'] == 1].index.tolist()
    
    exclude_cols = ['date', '_agentname', 'label', 'datetime']
    metric_cols = [col for col in df.columns if col not in exclude_cols]
    
    data = df[metric_cols].copy()
    data = data.replace([np.inf, -np.inf], np.nan)
    data = data.fillna(method='ffill').fillna(0)
    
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
    
    cv = data.std() / (data.mean().abs() + 1e-10)
    cv = cv.sort_values(ascending=False)
    
    selected = cv.head(n_metrics).index.tolist()
    
    print(f"✓ 변동성 기반 상위 {n_metrics}개 선택")
    
    return data[selected], selected


def run_granger_analysis(data, anomaly_indices, max_lag=10):
    """Granger-RCA 분석"""
    print("\n" + "="*60)
    print("3. Granger-RCA 분석")
    print("="*60)
    
    normal_mask = np.ones(len(data), dtype=bool)
    normal_mask[anomaly_indices] = False
    train_data = data[normal_mask].iloc[:1000]
    
    print(f"✓ 학습 데이터: {len(train_data)}개")
    
    grca = GrangerRCA(max_lag=max_lag, significance=0.05)
    grca.learn_structure(train_data)
    
    print(f"✓ 분석 완료")
    
    return grca


# ============================================================
# 메인 실행
# ============================================================
def main():
    """메인 실행 함수"""
    print("\n" + "="*70)
    print("DB 서버 RCA 분석 + 이상 그룹별 상세 분석")
    print("="*70)
    
    # 경로 설정
    script_dir = Path(__file__).resolve().parent
    project_root = script_dir.parent
    
    # csv_path = project_root / 'data' / 'db_linux_nonPeak_merged_2025-05-27_10-51-17-056518_0900.csv'
    csv_path = project_root / 'data' / 'was_linux_nonPeak_merged_2025-05-27_10-51-17-069178_0900.csv'
    
    output_dir = script_dir / 'outputs'
    output_dir.mkdir(exist_ok=True)
    
    print(f"\n[경로 정보]")
    print(f"CSV 파일: {csv_path}")
    print(f"출력 폴더: {output_dir}")
    
    if not csv_path.exists():
        print(f"\n[ERROR] CSV 파일을 찾을 수 없습니다!")
        return
    
    # 분석 실행
    data, anomaly_indices, datetime_series = load_and_prepare_data(csv_path)
    selected_data, selected_cols = select_important_metrics(data, n_metrics=15)
    grca = run_granger_analysis(selected_data, anomaly_indices, max_lag=10)
    
    # ⭐ 이상 그룹별 상세 분석
    results, groups = analyze_all_anomaly_groups(
        data=selected_data,
        anomaly_indices=anomaly_indices,
        datetime_series=datetime_series,
        grca=grca,
        output_dir=output_dir / 'anomaly_groups',
        max_gap=3,
        context_window=50
    )
    
    print("\n" + "="*70)
    print("모든 분석 완료!")
    print(f"결과 저장: {output_dir.resolve()}")
    print(f"  - 이상 그룹 그래프: anomaly_groups/ 폴더")
    print(f"  - TXT 요약: anomaly_groups_summary.txt")
    if EXCEL_AVAILABLE:
        print(f"  - Excel 요약: anomaly_groups_summary.xlsx")
    print("="*70 + "\n")
    
    return selected_data, anomaly_indices, grca, results


if __name__ == "__main__":
    try:
        data, anomaly_indices, grca, results = main()
        print("\n✅ 실행 성공!")
    except Exception as e:
        print(f"\n[ERROR] 실행 중 오류:")
        print(f"  {e}")
        import traceback
        traceback.print_exc()
