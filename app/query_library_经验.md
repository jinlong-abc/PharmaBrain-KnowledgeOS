# 1
clinicaltrials数据库的临床实验和蛋白靶点（蛋白名，uniprot，gene都无法对应--历史遗留保密监管不要求多问题叠加问题，只有药品名）：
    采取策略使用open targets数据库接驳，最好不要用chembl数据库接驳，chembl化合物有可能对应大量靶点（建kg时没有考虑一个药物多个靶点，但是只针对一个靶点做了临床，
    并非全做了临床），导致临床会关联到该药物的所有靶点即使没有真的做临床实验
    ictrp的数据也写进了/data/silver/clinicaltrials.db
