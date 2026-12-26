from pathlib import Path
import openpyxl,docx
p=Path(__file__).parent
w=openpyxl.load_workbook(p/'check.xlsx')
assert list(w.active.values)==[('编号','满意度','建议'),('0001',4,'<&说明'),('0002',5,'=1+2')]
assert w.active['C3'].data_type=='s'
d=docx.Document(p/'check.docx')
assert d.tables[0].cell(1,2).text=='<&说明'
assert d.paragraphs[1].text=='测试问卷'
print('PASS Word table + heading and Excel text, numeric values, leading zero and formula-like text')
