from src.utils.validator import solus_validate, solu_validate

if __name__ == "__main__":
    pname = 'muni-fsps-spr17c'
    xml_path = "/home/scxsz1/zsh/Gragh_itc2019/data/problem_instances"
    solu_path = f"/home/scxsz1/zsh/Gragh_itc2019/data/solutions/{pname}"
    solus_validate(pname, xml_path, solu_path)