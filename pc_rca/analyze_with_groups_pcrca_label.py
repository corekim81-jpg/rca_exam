#!/usr/bin/env python3
"""
PC-RCA 기반 DB 서버 RCA 분석 + 이상 그룹별 상세 분석
Label 컬럼(label=1) 기반 이상 탐지
"""

import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.patches import Rectangle

warnings.filterwarnings("ignore")

# 한글 폰트 설정 (Windows)
plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False

# causal-learn 확인
try:
    from causallearn.search.ConstraintBased.PC import pc
    from causallearn.utils.cit import fisherz

    CAUSALLEARN_AVAILABLE = True
    print("✓ causal-learn 사용 가능")
except ImportError:
    CAUSALLEARN_AVAILABLE = False
    print("⚠️ causal-learn 없음 - 설치: pip install causal-learn")

# openpyxl 사용 가능 여부 확인
try:
    import openpyxl

    EXCEL_AVAILABLE = True
    print("✓ openpyxl 사용 가능 - Excel 파일 생성됨")
except ImportError:
    EXCEL_AVAILABLE = False
    print("⚠️ openpyxl 없음 - Excel 생성 건너뜀 (TXT만 생성)")


# ============================================================
# PC-RCA 클래스
# ============================================================
class PC_RCA:
    """PC 알고리즘 기반 근본 원인 분석"""

    def __init__(self, alpha=0.05, indep_test="fisherz"):
        self.alpha = alpha
        self.indep_test = indep_test
        self.graph = None
        self.variables = None

    def learn_structure(self, data):
        """PC 알고리즘으로 인과 그래프 학습"""
        if not CAUSALLEARN_AVAILABLE:
            raise ImportError("causal-learn이 설치되지 않았습니다.")

        self.variables = data.columns.tolist()
        data_array = data.values

        print(f"PC 알고리즘 실행 중... (alpha={self.alpha})")

        # PC 알고리즘 실행
        cg = pc(
            data_array,
            alpha=self.alpha,
            indep_test=self.indep_test,
            show_progress=False,
        )

        # GeneralGraph에서 adjacency matrix 추출
        self.graph = cg.G.graph

        # 인과 관계 개수 카운트
        n_edges = np.sum(np.abs(self.graph) > 0) // 2  # 양방향이므로 2로 나눔
        print(f"인과 관계 {n_edges}개 발견")

        return self

    def find_root_causes_temporal(self, data, anomaly_window, target_var, top_k=5):
        """
        타겟 변수의 근본 원인 찾기

        PC 알고리즘은 lag 정보를 제공하지 않으므로,
        각 원인의 lag는 0으로 반환
        """
        if self.graph is None:
            raise ValueError("먼저 learn_structure()를 실행하세요.")

        if target_var not in self.variables:
            return []

        target_idx = self.variables.index(target_var)

        # 타겟 변수로 향하는 엣지를 가진 변수들 찾기
        causes = []
        for i, var in enumerate(self.variables):
            if i == target_idx:
                continue

            # graph[i, target_idx]: i -> target 방향의 엣지
            edge_value = self.graph[i, target_idx]

            if edge_value == 1:  # i -> target 엣지가 있으면
                # 스코어는 단순히 1.0으로 설정 (PC는 강도를 제공하지 않음)
                score = 1.0
                lag = 0  # PC는 lag 정보 없음
                causes.append((var, score, lag))

        # 변수명 알파벳 순으로 정렬
        causes.sort(key=lambda x: x[0])

        # Top K개만 반환
        return causes[:top_k]


# ============================================================
# 이상 그룹 찾기
# ============================================================
def find_anomaly_groups(anomaly_indices, max_gap=3):
    """연속된 이상치를 그룹으로 묶기"""
    if not anomaly_indices:
        return []

    groups = []
    current = [anomaly_indices[0]]

    for idx in anomaly_indices[1:]:
        if idx - current[-1] <= max_gap:
            current.append(idx)
        else:
            groups.append(current)
            current = [idx]

    groups.append(current)

    return groups


# ============================================================
# 그룹별 분석 및 시각화
# ============================================================
def analyze_anomaly_group(
    group_idx,
    group_indices,
    data,
    datetime_series,
    pcrca,
    normal_stats,
    output_dir,
    context_window=50,
):
    """단일 이상 그룹 분석 및 시각화"""

    start_idx = group_indices[0]
    end_idx = group_indices[-1]

    # 타겟 변수 선택 (이상 구간에서 가장 이상한 메트릭)
    anomaly_data = data.iloc[group_indices]

    z_scores = {}
    for col in data.columns:
        mean = normal_stats[col]["mean"]
        std = normal_stats[col]["std"]
        if std > 0:
            z = np.abs((anomaly_data[col].mean() - mean) / std)
            z_scores[col] = z

    target_var = max(z_scores.items(), key=lambda x: x[1])[0]

    # PC-RCA로 근본 원인 찾기
    try:
        causes = pcrca.find_root_causes_temporal(
            data, (start_idx, end_idx), target_var, top_k=5
        )
    except Exception as e:
        print(f"    ⚠️ RCA 실패: {e}")
        causes = []

    # 시각화 윈도우
    window_start = max(0, start_idx - context_window)
    window_end = min(len(data), end_idx + context_window + 1)

    # 그래프 생성
    visualize_anomaly_group(
        group_idx,
        group_indices,
        data,
        datetime_series,
        target_var,
        causes,
        normal_stats,
        window_start,
        window_end,
        output_dir,
    )

    # 결과 반환
    return {
        "group_idx": group_idx,
        "start_time": datetime_series.iloc[start_idx],
        "end_time": datetime_series.iloc[end_idx],
        "duration": len(group_indices),
        "target_var": target_var,
        "target_z_score": z_scores[target_var],
        "causes": causes,
        "output_file": f"anomaly_group_{group_idx:03d}.png",
    }


def visualize_anomaly_group(
    group_idx,
    group_indices,
    data,
    datetime_series,
    target_var,
    causes,
    normal_stats,
    window_start,
    window_end,
    output_dir,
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

    ax1.plot(
        window_time,
        window_data[target_var],
        linewidth=2,
        label=target_var,
        color="#2E86AB",
    )

    mean = normal_stats[target_var]["mean"]
    std = normal_stats[target_var]["std"]

    ax1.axhline(mean, color="green", linestyle="--", alpha=0.5, label="정상 평균")
    ax1.axhline(mean + 2 * std, color="orange", linestyle=":", alpha=0.5, label="±2σ")
    ax1.axhline(mean - 2 * std, color="orange", linestyle=":", alpha=0.5)

    anomaly_time = datetime_series.iloc[group_indices]
    anomaly_values = data.iloc[group_indices][target_var]
    ax1.scatter(
        anomaly_time,
        anomaly_values,
        color="red",
        s=100,
        zorder=5,
        label="이상 시점",
        marker="x",
    )

    ax1.axvspan(
        datetime_series.iloc[start_idx],
        datetime_series.iloc[end_idx],
        alpha=0.2,
        color="red",
        label="이상 구간",
    )

    ax1.set_title(
        f"이상 그룹 #{group_idx}: {target_var} 시계열\n"
        f"{datetime_series.iloc[start_idx]} ~ {datetime_series.iloc[end_idx]}",
        fontsize=14,
        fontweight="bold",
        pad=10,
    )
    ax1.set_ylabel(target_var, fontsize=11)
    ax1.legend(loc="upper left", fontsize=9)
    ax1.grid(True, alpha=0.3)

    # 2-4. 상위 3개 근본 원인 시계열
    top_causes = causes[:3] if len(causes) >= 3 else causes

    for i, (cause_var, score, lag) in enumerate(top_causes):
        ax = fig.add_subplot(gs[i + 1, 0])

        ax.plot(
            window_time,
            window_data[cause_var],
            linewidth=1.5,
            label=cause_var,
            color="#A23B72",
        )

        mean = normal_stats[cause_var]["mean"]
        std = normal_stats[cause_var]["std"]
        ax.axhline(mean, color="green", linestyle="--", alpha=0.3)
        ax.axhline(mean + 2 * std, color="orange", linestyle=":", alpha=0.3)
        ax.axhline(mean - 2 * std, color="orange", linestyle=":", alpha=0.3)

        ax.axvspan(
            datetime_series.iloc[start_idx],
            datetime_series.iloc[end_idx],
            alpha=0.15,
            color="red",
        )

        # PC-RCA는 lag=0 (시간 지연 정보 없음)
        ax.set_title(
            f"#{i+1} 근본 원인: {cause_var} (점수={score:.2f})",
            fontsize=11,
            fontweight="bold",
        )
        ax.set_ylabel(cause_var, fontsize=9)
        ax.legend(loc="upper left", fontsize=8)
        ax.grid(True, alpha=0.3)

        if i < 2:
            ax.set_xticklabels([])

    # 5. 메트릭별 변화량
    ax5 = fig.add_subplot(gs[1:3, 1])

    changes = {}
    for col in data.columns:
        mean = normal_stats[col]["mean"]
        std = normal_stats[col]["std"]
        anom_mean = data.iloc[group_indices][col].mean()

        if std > 0:
            changes[col] = (anom_mean - mean) / std
        else:
            changes[col] = 0

    sorted_changes = sorted(changes.items(), key=lambda x: abs(x[1]), reverse=True)[:10]

    metrics = [item[0] for item in sorted_changes]
    values = [item[1] for item in sorted_changes]
    colors = ["red" if v > 0 else "blue" for v in values]

    bars = ax5.barh(range(len(metrics)), values, color=colors, alpha=0.7)

    for i, (bar, val) in enumerate(zip(bars, values)):
        if abs(val) > 2:
            bar.set_edgecolor("black")
            bar.set_linewidth(2)

    ax5.set_yticks(range(len(metrics)))
    ax5.set_yticklabels(metrics, fontsize=9)
    ax5.axvline(0, color="black", linewidth=1)
    ax5.axvline(2, color="orange", linestyle=":", alpha=0.5)
    ax5.axvline(-2, color="orange", linestyle=":", alpha=0.5)
    ax5.set_xlabel("표준편차 변화량", fontsize=10)
    ax5.set_title("메트릭별 이상 강도", fontsize=11, fontweight="bold")
    ax5.grid(True, axis="x", alpha=0.3)

    # 6. 원인-결과 네트워크
    ax6 = fig.add_subplot(gs[3, 1])

    if causes:
        y_pos = np.linspace(1, 0.2, len(causes) + 1)

        target_x = 0.7
        target_y = y_pos[0]
        ax6.scatter(
            [target_x],
            [target_y],
            s=800,
            c="red",
            alpha=0.6,
            edgecolors="darkred",
            linewidth=2,
            zorder=5,
        )
        ax6.text(
            target_x,
            target_y,
            target_var,
            ha="center",
            va="center",
            fontsize=9,
            fontweight="bold",
        )

        for i, (cause_var, score, lag) in enumerate(causes):
            cause_x = 0.3
            cause_y = y_pos[i + 1]

            ax6.scatter(
                [cause_x],
                [cause_y],
                s=400,
                c="orange",
                alpha=0.6,
                edgecolors="darkorange",
                linewidth=1.5,
                zorder=5,
            )
            ax6.text(cause_x, cause_y, cause_var, ha="center", va="center", fontsize=8)

            ax6.annotate(
                "",
                xy=(target_x - 0.05, target_y),
                xytext=(cause_x + 0.05, cause_y),
                arrowprops=dict(arrowstyle="->", lw=1.5, color="purple", alpha=0.6),
            )

            mid_x = (cause_x + target_x) / 2
            mid_y = (cause_y + target_y) / 2
            ax6.text(
                mid_x,
                mid_y,
                f"{score:.1f}",
                fontsize=8,
                color="purple",
                bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.7),
            )
    else:
        ax6.text(
            0.5,
            0.5,
            "근본 원인 없음",
            ha="center",
            va="center",
            fontsize=12,
            color="gray",
        )

    ax6.set_xlim(0, 1)
    ax6.set_ylim(0, 1.2)
    ax6.axis("off")
    ax6.set_title("인과 관계 네트워크 (PC-RCA)", fontsize=11, fontweight="bold")

    # 저장
    output_file = output_dir / f"anomaly_group_{group_idx:03d}.png"
    plt.savefig(output_file, dpi=100, bbox_inches="tight")
    plt.close()

    print(
        f"  그룹 #{group_idx:3d}/{group_indices[0]:4d} 분석 중... ✓ {output_file.name}"
    )


# ============================================================
# 정상 통계 계산
# ============================================================
def compute_normal_stats(data, anomaly_indices):
    """정상 구간의 통계 계산"""
    normal_mask = np.ones(len(data), dtype=bool)
    normal_mask[anomaly_indices] = False
    normal_data = data[normal_mask]

    stats = {}
    for col in data.columns:
        stats[col] = {
            "mean": normal_data[col].mean(),
            "std": normal_data[col].std(),
            "min": normal_data[col].min(),
            "max": normal_data[col].max(),
        }

    return stats


# ============================================================
# 요약 리포트
# ============================================================
def remove_timezone(dt):
    """Timestamp에서 timezone 제거 (Excel 호환)"""
    if dt is None:
        return None

    if hasattr(dt, "tz_localize"):
        if dt.tzinfo is not None:
            return dt.tz_localize(None)
        return dt

    if hasattr(dt, "replace") and dt.tzinfo is not None:
        return dt.replace(tzinfo=None)

    return dt


def create_summary_report(results, output_dir):
    """전체 요약 리포트 생성"""
    print("\n요약 리포트 생성 중...")

    # TXT 리포트
    txt_path = output_dir / "anomaly_groups_summary.txt"

    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("=" * 70 + "\n")
        f.write("PC-RCA 이상 그룹 분석 요약 리포트\n")
        f.write("=" * 70 + "\n\n")

        f.write(f"총 이상 그룹: {len(results)}개\n\n")

        f.write("=" * 70 + "\n")
        f.write("그룹별 상세 정보\n")
        f.write("=" * 70 + "\n\n")

        for result in results:
            f.write(f"그룹 #{result['group_idx']}\n")
            f.write("-" * 70 + "\n")
            f.write(f"  시작: {result['start_time']}\n")
            f.write(f"  종료: {result['end_time']}\n")
            f.write(f"  지속: {result['duration']}분\n")
            f.write(f"  타겟: {result['target_var']}\n")
            f.write(f"  Z-score: {result['target_z_score']:.2f}\n")
            f.write(f"  그래프: {result['output_file']}\n")

            f.write(f"\n  근본 원인:\n")
            if result["causes"]:
                for i, (var, score, lag) in enumerate(result["causes"], 1):
                    f.write(f"    {i}. {var} (점수={score:.2f})\n")
            else:
                f.write("    (없음)\n")

            f.write("\n")

    print(f"✓ TXT 리포트: {txt_path.name}")

    # Excel 리포트
    if EXCEL_AVAILABLE:
        excel_path = output_dir / "anomaly_groups_summary.xlsx"

        rows = []
        for result in results:
            start_time_no_tz = remove_timezone(result["start_time"])
            end_time_no_tz = remove_timezone(result["end_time"])

            causes_str = (
                ", ".join([f"{var}({score:.2f})" for var, score, _ in result["causes"]])
                if result["causes"]
                else "(없음)"
            )

            rows.append(
                {
                    "그룹": result["group_idx"],
                    "시작시간": start_time_no_tz,
                    "종료시간": end_time_no_tz,
                    "지속(분)": result["duration"],
                    "타겟변수": result["target_var"],
                    "Z-score": result["target_z_score"],
                    "근본원인": causes_str,
                    "그래프": result["output_file"],
                }
            )

        df_summary = pd.DataFrame(rows)
        df_summary.to_excel(excel_path, index=False, engine="openpyxl")

        print(f"✓ Excel 요약: {excel_path.name}")


# ============================================================
# 데이터 로드
# ============================================================
def load_and_prepare_data(csv_path):
    """CSV 데이터 로드 및 전처리"""
    print("\n" + "=" * 60)
    print("1. 데이터 로드 및 전처리")
    print("=" * 60)

    df = pd.read_csv(csv_path)
    print(f"✓ 원본 데이터: {len(df)}행 × {len(df.columns)}열")
    print(f"✓ 서버: {df['_agentname'].iloc[0]}")
    print(f"✓ 기간: {df['date'].min()} ~ {df['date'].max()}")
    print(f"✓ 이상: {df['label'].sum()}개 ({df['label'].sum()/len(df)*100:.2f}%)")

    df["datetime"] = pd.to_datetime(df["date"])
    df = df.sort_values("datetime").reset_index(drop=True)

    # ⭐ label=1인 시점을 이상치로 사용
    anomaly_indices = df[df["label"] == 1].index.tolist()

    exclude_cols = ["date", "_agentname", "label", "datetime"]
    metric_cols = [col for col in df.columns if col not in exclude_cols]

    data = df[metric_cols].copy()

    # 숫자 컬럼만 선택
    numeric_cols = data.select_dtypes(include=[np.number]).columns
    if len(numeric_cols) < len(data.columns):
        excluded = set(data.columns) - set(numeric_cols)
        print(f"✓ 비숫자 컬럼 제거: {excluded}")
    data = data[numeric_cols]

    data = data.replace([np.inf, -np.inf], np.nan)
    data = data.fillna(method="ffill").fillna(0)

    constant_cols = data.columns[data.std() == 0].tolist()
    if constant_cols:
        print(f"✓ 상수 컬럼 제거: {len(constant_cols)}개")
        data = data.drop(columns=constant_cols)

    print(f"✓ 최종 메트릭: {len(data.columns)}개")

    return data, anomaly_indices, df["datetime"]


def select_important_metrics(data, n_metrics=15):
    """중요 메트릭 선택"""
    print("\n" + "=" * 60)
    print("2. 핵심 메트릭 선택")
    print("=" * 60)

    cv = data.std() / (data.mean().abs() + 1e-10)
    cv = cv.sort_values(ascending=False)

    selected = cv.head(n_metrics).index.tolist()

    print(f"✓ 변동성 기반 상위 {n_metrics}개 선택")

    return data[selected], selected


def run_pc_analysis(data, anomaly_indices, alpha=0.05):
    """PC-RCA 인과 그래프 학습"""
    print("\n" + "=" * 60)
    print("3. PC-RCA 인과 그래프 학습")
    print("=" * 60)

    if not CAUSALLEARN_AVAILABLE:
        raise ImportError("causal-learn이 설치되지 않았습니다.")

    pcrca = PC_RCA(alpha=alpha)
    pcrca.learn_structure(data)

    return pcrca


def analyze_all_groups(
    data, anomaly_indices, datetime_series, pcrca, output_dir, max_gap=3
):
    """모든 이상 그룹 분석"""
    print("\n" + "=" * 60)
    print("4. 이상 그룹별 상세 분석")
    print("=" * 60)

    output_dir.mkdir(parents=True, exist_ok=True)

    groups = find_anomaly_groups(anomaly_indices, max_gap=max_gap)
    print(f"✓ 총 {len(groups)}개 그룹 발견")

    # 정상 통계 계산
    normal_stats = compute_normal_stats(data, anomaly_indices)

    print(f"\n[상세 분석 시작...]")
    results = []

    for i, group in enumerate(groups, 1):
        try:
            result = analyze_anomaly_group(
                i, group, data, datetime_series, pcrca, normal_stats, output_dir
            )
            results.append(result)
        except Exception as e:
            print(f"  ⚠️ 그룹 #{i} 실패: {e}")

    print(f"\n✓ 분석 완료: {len(results)}/{len(groups)}개")

    return results


# ============================================================
# 메인
# ============================================================
def main():
    """메인 실행"""
    print("\n" + "=" * 60)
    print("PC-RCA 기반 DB 서버 RCA 분석")
    print("Label 기반 이상 탐지 (label=1)")
    print("=" * 60)

    if not CAUSALLEARN_AVAILABLE:
        print("\n[ERROR] causal-learn이 설치되지 않았습니다.")
        print("설치: pip install causal-learn")
        return

    # 경로 설정
    script_dir = Path(__file__).resolve().parent
    project_root = script_dir.parent
    csv_path = (
        project_root
        / "data"
        / "db_linux_nonPeak_merged_2025-05-27_10-51-17-056518_0900.csv"
    )

    output_dir = script_dir / "outputs"

    if not csv_path.exists():
        print(f"\n[ERROR] CSV 파일 없음: {csv_path}")
        return

    # 분석 실행
    data, anomaly_indices, datetime_series = load_and_prepare_data(csv_path)
    # 1. 메트릭 개수 조정 n_metrics=20
    selected_data, selected_cols = select_important_metrics(data, n_metrics=15)
    # 2. PC 알고리즘 엄격도 조정  alpha=0.01 (엄격), alpha=0.10(완화)
    pcrca = run_pc_analysis(selected_data, anomaly_indices, alpha=0.10)
    # 3. 그룹 묶기 간격  # 3 → 5분
    results = analyze_all_groups(
        selected_data, anomaly_indices, datetime_series, pcrca, output_dir, max_gap=5
    )

    # 요약 리포트
    create_summary_report(results, output_dir)

    print("\n" + "=" * 60)
    print("모든 분석 완료!")
    print(f"결과: {output_dir.resolve()}/")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    try:
        main()
        print("\n✅ 실행 성공!")
    except Exception as e:
        print(f"\n[ERROR] 실행 중 오류:")
        print(f"  {e}")
        import traceback

        traceback.print_exc()
