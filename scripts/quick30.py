import csv
with open('data/pl5_history.csv',encoding='utf-8-sig') as f:
    rows = list(csv.reader(f))[1:121]
rows.reverse()
last30=rows[-30:]
last120=rows

for p in range(4):
    freq120={str(d):0 for d in range(10)}
    freq30={str(d):0 for d in range(10)}
    for row in last120:
        freq120[row[p+1]]+=1
    for row in last30:
        freq30[row[p+1]]+=1
    rev30=list(reversed(last30))
    miss30={str(d):0 for d in range(10)}
    for d in range(10):
        ds=str(d)
        m=0
        for row in rev30:
            if row[p+1]==ds:break
            m+=1
        miss30[ds]=m
    s30=sorted(freq30.items(),key=lambda x:-x[1])
    print(f'P{p+1} 近30期: {",".join(f"{d}({c})" for d,c in s30)}')
    cont30=[(d,freq30[str(d)],miss30[str(d)]) for d in range(10) if freq30[str(d)]>=3 and miss30[str(d)]<=7]
    s120=sorted(freq120.items(),key=lambda x:-x[1])
    cont120=[d for d,_ in s120[:3]]
    print(f'  120期Top3延续: {cont120}')
    print(f'  30期延续(f>=3,m<=7): {cont30}')
    # intersection
    inter=set(cont120)&set([str(d) for d,_,_ in cont30])
    print(f'  交集: {inter}')
print()
# Latest 10 & 7 period details
for p in range(4):
    last10=last120[-10:]
    last7=last120[-7:]
    f10={str(d):0 for d in range(10)}
    f7={str(d):0 for d in range(10)}
    for row in last10: f10[row[p+1]]+=1
    for row in last7: f7[row[p+1]]+=1
    print(f'P{p+1} last7: {[d for d,c in f7.items() if c>=1]}')
    print(f'P{p+1} last10 freq: {dict((d,c) for d,c in f10.items() if c>=1)}')
