from src.utils.validator import solus_validate, solu_validate
from src.utils.dataReader import PSTTReader

if __name__ == "__main__":
    pname = 'tg-spr18'
    xml_path = "/home/scxsz1/FYP/Gragh_itc2019/data/instances"
    # solu_path = f"/home/scxsz1/zsh/Gragh_itc2019/data/solutions/{pname}"
    
    # solus_validate(pname, xml_path, solu_path)

    solu_path = "/home/scxsz1/FYP/Gragh_itc2019/results/scheme_i_tg-spr18/"
    solu_file = "solution_tg-spr18.xml"
    file = f'{xml_path}/{pname}.xml'
    reader = PSTTReader(file)
    valid, result = solu_validate(pname, xml_path, solu_path, solu_file, reader)
    if valid:
        solution_res = solu_file, result["Total_cost"], result["Time penalty"], result["Room penalty"], result["Distribution penalty"]
        print("Valid Solution: ", solution_res[0])
        print("Total_cost: ", solution_res[1])
        print("Time penalty: ", solution_res[2])
        print("Room penalty: ", solution_res[3])
        print("Distribution penalty: ", solution_res[4])
    else:
        for key, value in result.items():
            print(key, ": ", value)