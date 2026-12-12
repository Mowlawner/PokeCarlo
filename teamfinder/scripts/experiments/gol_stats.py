import re, sys, collections
for f in sys.argv[1:]:
    games = open(f).read().split("##### game ")[1:]
    fainted = 0; dealt = collections.defaultdict(list); aimed = collections.Counter(); ours = collections.Counter(); turns = []; theirs = collections.Counter(); heal = 0
    for g in games:
        if re.search(r"OPP Golisopod FAINTED", g): fainted += 1
        turns.append(int(re.findall(r"-- turn (\d+)", g)[-1]))
        for m in re.finditer(r"^  US  (\S+): (.+?)(?: -> (OPP \S+))?\n((?:      .*\n)*)", g, re.M):
            ours[m.group(2)] += 1
            if m.group(3) == "OPP Golisopod":
                aimed[m.group(2)] += 1
                d = re.search(r"OPP Golisopod -> (\d+)/100", m.group(4))
        for m in re.finditer(r"^  OPP Golisopod: (.+?)(?: -> (US \S+))?\n", g, re.M): theirs[m.group(1)] += 1
    print(f, "games", len(games), "Golisopod fainted in", fainted, "avg turns", sum(turns) / len(turns))
    print("  our moves aimed at Golisopod:", aimed.most_common(8))
    print("  Golisopod moves:", theirs.most_common(6))
    print("  our most-used moves:", ours.most_common(8))
