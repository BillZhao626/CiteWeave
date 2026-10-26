"""Original synthetic math source, independent of benchmark or third-party documents."""

WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MATH_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def synthetic_body(runs=3):
    properties = '<w:rPr><w:rFonts w:ascii="Original Synthetic Font"/><w:b/><w:lang w:val="en-US"/></w:rPr>'
    content = "".join(f"<m:r>{properties}<m:t>variable{index}</m:t></m:r>" for index in range(runs))
    return f'<w:p><w:r><w:t>Original synthetic equation: </w:t></w:r><m:oMath><m:f><m:fPr><m:type m:val="bar"/></m:fPr><m:num><m:sSub><m:e>{content}</m:e><m:sub><m:r><m:t>i</m:t></m:r></m:sub></m:sSub></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f></m:oMath><w:r><w:t> exact ending.</w:t></w:r></w:p>'
