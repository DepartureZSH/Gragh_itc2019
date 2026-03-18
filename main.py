from src.utils.dataReader import PSTTReader
from src.utils.validator import solus_validate, solu_validate
import os
import yaml
import logging
import pathlib
folder = pathlib.Path(__file__).parent.resolve()

def load_cfg(path: str):
    with open(path, "r") as f:
        return yaml.safe_load(f)

def setup_logger(logger_name, log_file, level=logging.INFO):
    l = logging.getLogger(logger_name)
    formatter = logging.Formatter('%(asctime)s : %(message)s')
    fileHandler = logging.FileHandler(log_file, mode='w')
    fileHandler.setFormatter(formatter)
    streamHandler = logging.StreamHandler()
    streamHandler.setFormatter(formatter)

    l.setLevel(level)
    l.addHandler(fileHandler)
    l.addHandler(streamHandler) 

def startup(data_folder, output_folder, instance, matrix=False):
    pname = instance
    # 设置log的格式
    os.makedirs(f"{output_folder}/{pname}", exist_ok=True)
    setup_logger(pname, f"{output_folder}/{pname}/{pname}.log")
    logger = logging.getLogger(pname)
    xml_path = f"{data_folder}/instances"
    file = f"{xml_path}/{pname}.xml"
    reader = PSTTReader(file, matrix)
    solu_path = f"{data_folder}/solutions/{pname}/"
    valid_solu = solus_validate(pname, xml_path, solu_path)
    print("valid_solutions: ", len(valid_solu))
    return reader, logger

def main():
    config = load_cfg(f"{folder}/config.yaml")
    output_folder = config["solution"]["output"]
    if config['data']['isthrough']:
        data_folder = config["data"]["folder"]
        for fileName in os.listdir(f"{data_folder}/instances/"):
            if fileName.endswith('.xml'):
                pname = fileName.split('.xml')[0]
                reader, logger = startup(data_folder, output_folder, pname)
                # Tools = tools(logger, config)
                # train(reader, logger, Tools, output_folder, fileName, config, quickrun)
    else:
        data_folder = config["data"]["folder"]
        instance = config["data"]["instance"]
        reader, logger = startup(data_folder, output_folder, instance)
        # Tools = tools(logger, config)
        # train(reader, logger, Tools, output_folder, fileName, config, quickrun)

if __name__ == "__main__":
    main()

# if __name__ == "__main__":
#     pname = 'muni-fsps-spr17'
#     xml_path = "/home/scxsz1/zsh/Learning/MARL/PSTT/data/batch/batch2_done"
#     solu_path = f"/home/scxsz1/zsh/Learning/MARL/PSTT/MIP/solutions/batch/batch2/{pname}"
#     solus_validate(pname, xml_path, solu_path)

    # solu_file = "solution74_pu-llr-spr17.xml"
    # result = solu_validate(pname, xml_path, solu_path, solu_file)
    # Total_cost = result["Total_cost"]