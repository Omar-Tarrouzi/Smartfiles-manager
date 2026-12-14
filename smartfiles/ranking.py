def features(terms, path, media, similarity):
    from .selection import words

    def overlap(text):
        return len(terms & words(text)) / len(terms)

    return {
        "semantic": similarity,
        "name_overlap": overlap(path),
        "description_overlap": overlap(media.get("description", "")),
        "tag_overlap": overlap(" ".join(media.get("tags", []))),
    }
