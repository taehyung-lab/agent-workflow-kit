def preview(purchase, event_points=None):
    if event_points is not None:
        return event_points
    return purchase * 5 // 1000 * 10


if __name__ == "__main__":
    assert preview(4740) == 230
    assert preview(4740, 230) == 230
    assert preview(4740, 237) == 237
