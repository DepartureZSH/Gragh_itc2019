import pathlib
import torch
import numpy as np
import xml.etree.ElementTree as ET

class PSTTReader:
    def __init__(self, xml_path):
        self.path = pathlib.Path(xml_path)
        if not self.path.exists():
            raise FileNotFoundError(self.path)
        
        self.tree = ET.parse(str(xml_path))
        self.root = self.tree.getroot()

        # 根：problem/solution 二择一或二者并存（某些文件仅 problem，某些仅 solution，也可能 problem 内附 sample solution）
        if self.root.tag not in ("problem", "solution"):
            raise ValueError(f"Unsupported root tag: {self.root.tag}")
        
        # 公共元信息
        self.problem_name = None
        self.runtime = 0.0

        self._parse()

    # ---------- 顶层调度 ----------
    def _parse(self):
        self._parse_problem(self.root)
    
    # ---------- Problem ----------
    def _parse_problem(self, problem: ET.Element):
        # 根属性：name / nrDays / nrWeeks / slotsPerDay
        self.problem_name = problem.attrib.get("name")
        self.runtime = problem.attrib.get("runtime")

        # classes
        class_node = problem.find("class")
        if class_node is not None:
            self.classes = self._parse_classes(problem)
    
    def _parse_classes(self, problem: ET.Element):
        classes = {}
        for i, c in enumerate(problem.findall("class")):
            cid = c.attrib["id"]
            weeks_bits = c.attrib.get("weeks")
            days_bits = c.attrib.get("days")
            start = self._to_int(c.attrib.get("start"))
            rid = c.attrib.get('room')
            classes[cid] = {
                "optional_time": (weeks_bits, days_bits, start) if weeks_bits else None,
                "room": rid
            }
        return classes
    
    @staticmethod
    def bits_to_list(bits):
        return [i for i, bit in enumerate(list(bits)) if bit == "1"]

    @staticmethod
    def _to_int(x, default = None):
        if x is None:
            return default
        try:
            return int(x)
        except Exception:
            return default


