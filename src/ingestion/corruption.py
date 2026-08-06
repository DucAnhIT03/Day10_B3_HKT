from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def corrupt_clean_dataframe(
    df: pd.DataFrame,
    output_log_path,    
) -> pd.DataFrame:
    """Simulate multiple forms of data corruption.

    Corruption types:
    1. Drop some latest records.
    2. Blank summary in some rows.
    3. Inject noise into text_for_embedding.
    4. Truncate some titles.
    5. Make some published dates stale.
    6. Add duplicate rows.
    7. Rebuild text_for_embedding where appropriate.
    8. Write corruption log.
    """

   
    corrupted_df = df.copy(deep=True).reset_index(drop=True)

    
    corruption_log = {
        "original_record_count": len(df),
        "corruptions": {},
    }

    # Nếu dataframe rỗng thì ghi log và trả luôn
    if corrupted_df.empty:
        corruption_log["final_record_count"] = 0
        _write_log(corruption_log, output_log_path)
        return corrupted_df

    # =========================================================
    # 1. DROP SOME LATEST RECORDS
    # =========================================================

    
    drop_count = max(1, len(corrupted_df) // 10)

    if "published" in corrupted_df.columns:
        published_dates = pd.to_datetime(
            corrupted_df["published"],
            errors="coerce",
        )

        latest_indices = (
            published_dates
            .sort_values(ascending=False)
            .index[:drop_count]
            .tolist()
        )
    else:
        latest_indices = corrupted_df.index[:drop_count].tolist()

    dropped_ids = _get_paper_ids(
        corrupted_df,
        latest_indices,
    )

    corrupted_df = (
        corrupted_df
        .drop(index=latest_indices)
        .reset_index(drop=True)
    )

    corruption_log["corruptions"]["dropped_latest_records"] = {
        "count": len(latest_indices),
        "paper_ids": dropped_ids,
    }

    if corrupted_df.empty:
        corruption_log["final_record_count"] = 0
        _write_log(corruption_log, output_log_path)
        return corrupted_df

    # =========================================================
    # 2. BLANK SUMMARY
    # =========================================================

    if "summary" in corrupted_df.columns:
        blank_count = max(
            1,
            len(corrupted_df) // 10,
        )

        blank_indices = corrupted_df.index[:blank_count].tolist()

        corrupted_df.loc[
            blank_indices,
            "summary",
        ] = ""

        corruption_log["corruptions"]["blank_summaries"] = {
            "count": len(blank_indices),
            "paper_ids": _get_paper_ids(
                corrupted_df,
                blank_indices,
            ),
        }

    # =========================================================
    # 3. INJECT NOISE INTO TEXT
    # =========================================================

    noisy_indices = []

    if "text_for_embedding" in corrupted_df.columns:
        noise_count = max(
            1,
            len(corrupted_df) // 10,
        )

        start = min(
            len(corrupted_df) // 4,
            len(corrupted_df) - 1,
        )

        noisy_indices = corrupted_df.index[
            start:start + noise_count
        ].tolist()

        noise = " RANDOM_NOISE_XYZ_123 !!! ### "

        for index in noisy_indices:
            old_text = corrupted_df.at[
                index,
                "text_for_embedding",
            ]

            if pd.isna(old_text):
                old_text = ""

            corrupted_df.at[
                index,
                "text_for_embedding",
            ] = f"{old_text}{noise}"

        corruption_log["corruptions"]["noisy_text"] = {
            "count": len(noisy_indices),
            "paper_ids": _get_paper_ids(
                corrupted_df,
                noisy_indices,
            ),
        }

    # =========================================================
    # 4. TRUNCATE TITLE
    # =========================================================

    if "title" in corrupted_df.columns:
        truncate_count = max(
            1,
            len(corrupted_df) // 10,
        )

        start = min(
            len(corrupted_df) // 2,
            len(corrupted_df) - 1,
        )

        truncate_indices = corrupted_df.index[
            start:start + truncate_count
        ].tolist()

        for index in truncate_indices:
            title = corrupted_df.at[index, "title"]

            if pd.isna(title):
                title = ""

            title = str(title)

            keep_length = max(
                1,
                int(len(title) * 0.3),
            )

            corrupted_df.at[
                index,
                "title",
            ] = title[:keep_length]

        corruption_log["corruptions"]["truncated_titles"] = {
            "count": len(truncate_indices),
            "paper_ids": _get_paper_ids(
                corrupted_df,
                truncate_indices,
            ),
        }

    # =========================================================
    # 5. MAKE PUBLISHED DATE OLD
    # =========================================================

    if "published" in corrupted_df.columns:
        stale_count = max(
            1,
            len(corrupted_df) // 10,
        )

        stale_indices = corrupted_df.index[
            -stale_count:
        ].tolist()

        stale_date = pd.Timestamp("2000-01-01")

        for index in stale_indices:
            corrupted_df.at[
                index,
                "published",
            ] = "2000-01-01"

        # Nếu có age_days thì cập nhật luôn
        if "age_days" in corrupted_df.columns:
            today = pd.Timestamp.today().normalize()

            stale_age_days = (
                today - stale_date
            ).days

            corrupted_df.loc[
                stale_indices,
                "age_days",
            ] = stale_age_days

        corruption_log["corruptions"]["stale_dates"] = {
            "count": len(stale_indices),
            "paper_ids": _get_paper_ids(
                corrupted_df,
                stale_indices,
            ),
            "new_date": "2000-01-01",
        }

    # =========================================================
    # 6. ADD DUPLICATE ROWS
    # =========================================================

    duplicate_count = max(
        1,
        len(corrupted_df) // 10,
    )

    duplicate_rows = corrupted_df.iloc[
        :duplicate_count
    ].copy()

    duplicate_ids = (
        duplicate_rows["paper_id"]
        .astype(str)
        .tolist()
        if "paper_id" in duplicate_rows.columns
        else duplicate_rows.index.astype(str).tolist()
    )

    corrupted_df = pd.concat(
        [
            corrupted_df,
            duplicate_rows,
        ],
        ignore_index=True,
    )

    corruption_log["corruptions"]["duplicate_rows"] = {
        "count": duplicate_count,
        "paper_ids": duplicate_ids,
    }

    # =========================================================
    # 7. REBUILD text_for_embedding
    # =========================================================

    required_columns = {
        "title",
        "summary",
        "text_for_embedding",
    }

    if required_columns.issubset(
        corrupted_df.columns
    ):

        noisy_paper_ids = set(
            corruption_log[
                "corruptions"
            ]
            .get("noisy_text", {})
            .get("paper_ids", [])
        )

        for index, row in corrupted_df.iterrows():
            if "paper_id" in corrupted_df.columns:
                paper_id = str(row["paper_id"])
            else:
                paper_id = str(index)

            # Giữ nguyên text của record đã inject noise
            if paper_id in noisy_paper_ids:
                continue

            title = (
                ""
                if pd.isna(row["title"])
                else str(row["title"])
            )

            summary = (
                ""
                if pd.isna(row["summary"])
                else str(row["summary"])
            )

            new_text = f"{title}. {summary}".strip()

            corrupted_df.at[
                index,
                "text_for_embedding",
            ] = new_text

    # =========================================================
    # 8. WRITE CORRUPTION LOG
    # =========================================================

    corruption_log["final_record_count"] = len(
        corrupted_df
    )

    corruption_log["record_count_delta"] = (
        len(corrupted_df) - len(df)
    )

    _write_log(
        corruption_log,
        output_log_path,
    )

    return corrupted_df


def _get_paper_ids(
    df: pd.DataFrame,
    indices: list[int],
) -> list[str]:
    """Get paper IDs used in corruption log."""

    if not indices:
        return []

    if "paper_id" in df.columns:
        return (
            df.loc[
                indices,
                "paper_id",
            ]
            .astype(str)
            .tolist()
        )

    return [str(index) for index in indices]


def _write_log(
    log: dict,
    output_log_path,
) -> None:
    """Write corruption information to JSON file."""

    output_path = Path(output_log_path)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            log,
            file,
            ensure_ascii=False,
            indent=2,
        )