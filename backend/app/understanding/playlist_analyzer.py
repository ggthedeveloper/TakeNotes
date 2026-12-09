"""Playlist-level cross-lecture understanding preserving original lecture ordering."""

from collections import defaultdict

from app.understanding.schemas import (
    CrossLectureRelationship,
    LectureUnderstanding,
    PlaylistLectureSummary,
    PlaylistTopicEntry,
    PlaylistUnderstanding,
    RepeatedConceptEntry,
)


def aggregate_playlist_understanding(
    *,
    source_id: str,
    playlist_title: str,
    output_language: str,
    ordered_lectures: list[tuple[int, LectureUnderstanding]],
) -> PlaylistUnderstanding:
    """Synthesize playlist-level understanding from individually analyzed lectures.

    Preserves original playlist ordering and derives cross-lecture links strictly
    from concepts/prerequisites actually present across analyzed lectures.
    """
    ordered = sorted(ordered_lectures, key=lambda pair: pair[0])

    lecture_summaries: list[PlaylistLectureSummary] = []
    combined_topics: list[PlaylistTopicEntry] = []
    concept_occurrences: dict[str, list[tuple[str, str]]] = defaultdict(list)
    concept_display_names: dict[str, str] = {}
    lecture_concept_sets: list[tuple[str, str, set[str], list[str]]] = []

    for position, understanding in ordered:
        concept_titles = [c.title for c in understanding.concepts]
        topic_titles = [t.title for t in understanding.topic_sequence]
        lecture_summaries.append(
            PlaylistLectureSummary(
                lecture_id=understanding.lecture_id,
                lecture_title=understanding.lecture_title,
                playlist_position=position,
                main_topic=understanding.main_topic,
                topics=topic_titles,
                concept_titles=concept_titles,
            )
        )

        for topic in understanding.topic_sequence:
            combined_topics.append(
                PlaylistTopicEntry(
                    sequence_number=len(combined_topics) + 1,
                    lecture_id=understanding.lecture_id,
                    lecture_title=understanding.lecture_title,
                    topic_title=topic.title,
                    description=topic.description,
                    start_time=topic.start_time,
                    end_time=topic.end_time,
                )
            )

        norm_set: set[str] = set()
        prereq_list: list[str] = []
        for c in understanding.concepts:
            norm = c.title.strip().lower()
            if not norm:
                continue
            norm_set.add(norm)
            concept_display_names.setdefault(norm, c.title.strip())
            concept_occurrences[norm].append(
                (understanding.lecture_id, understanding.lecture_title)
            )
            prereq_list.extend(p.strip().lower() for p in c.prerequisites if p.strip())

        lecture_concept_sets.append(
            (understanding.lecture_id, understanding.lecture_title, norm_set, prereq_list)
        )

    repeated_concepts: list[RepeatedConceptEntry] = []
    for norm, occs in concept_occurrences.items():
        unique_lectures = list(dict.fromkeys(occs))
        if len(unique_lectures) >= 2:
            repeated_concepts.append(
                RepeatedConceptEntry(
                    concept_title=concept_display_names[norm],
                    lecture_ids=[lid for lid, _ in unique_lectures],
                    lecture_titles=[ltitle for _, ltitle in unique_lectures],
                    occurrence_count=len(unique_lectures),
                )
            )

    relationships: list[CrossLectureRelationship] = []
    prerequisite_graph: list[dict[str, str]] = []

    for i in range(len(lecture_concept_sets)):
        lid_a, title_a, concepts_a, _ = lecture_concept_sets[i]
        for j in range(i + 1, len(lecture_concept_sets)):
            lid_b, title_b, concepts_b, prereqs_b = lecture_concept_sets[j]
            shared = sorted(concepts_a & concepts_b)
            prereq_hits = sorted(concepts_a & set(prereqs_b))
            if prereq_hits:
                rel_type = "prerequisite"
                shared_display = [concept_display_names.get(k, k) for k in prereq_hits]
                evidence = (
                    f"Lecture '{title_b}' references prerequisite concept(s) "
                    f"{', '.join(shared_display)} introduced in '{title_a}'."
                )
                prerequisite_graph.append(
                    {
                        "prerequisite_lecture_id": lid_a,
                        "prerequisite_lecture_title": title_a,
                        "dependent_lecture_id": lid_b,
                        "dependent_lecture_title": title_b,
                        "concepts": ", ".join(shared_display),
                    }
                )
            elif shared:
                rel_type = "builds_upon" if j == i + 1 else "shared_concept"
                shared_display = [concept_display_names.get(k, k) for k in shared]
                evidence = (
                    f"Both '{title_a}' and '{title_b}' cover {', '.join(shared_display)}."
                )
            else:
                continue

            relationships.append(
                CrossLectureRelationship(
                    from_lecture_id=lid_a,
                    from_lecture_title=title_a,
                    to_lecture_id=lid_b,
                    to_lecture_title=title_b,
                    relationship_type=rel_type,
                    shared_concepts=shared_display,
                    evidence_note=evidence,
                )
            )

    subject_overview = (
        f"Playlist '{playlist_title}' synthesizes {len(ordered)} analyzed lecture(s) "
        f"covering {len(combined_topics)} sequential topic block(s) and "
        f"{len(repeated_concepts)} recurring cross-lecture concept(s)."
    )

    return PlaylistUnderstanding(
        source_id=source_id,
        playlist_title=playlist_title,
        output_language=output_language,
        subject_overview=subject_overview,
        lecture_summaries=lecture_summaries,
        combined_topic_sequence=combined_topics,
        repeated_concepts=repeated_concepts,
        cross_lecture_relationships=relationships,
        prerequisite_graph=prerequisite_graph,
    )
