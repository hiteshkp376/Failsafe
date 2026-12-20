"""The four classes the controller cares about, and the UVH-26 -> 4-class mapping."""
CLASSES = ["two_wheeler", "three_wheeler", "car", "bus_truck"]
CLASS_INDEX = {c: i for i, c in enumerate(CLASSES)}
