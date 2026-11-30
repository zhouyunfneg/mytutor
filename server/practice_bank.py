"""精选练习：从 MDN 技能测试的吸收题型改编，不搬运教程正文。

每题保留来源链接与改编说明；答案/断言只留在服务端。当前先覆盖 HTML/CSS，
后续按语言包扩展。外部题与 AI 题共用 practice 的判题和复习排期。
"""

CURATED = {
    "html-css:m4s1p1": [
        {
            "id": "curated-mdn-selectors",
            "pack_id": "html-css",
            "point_id": "m4s1p1",
            "task": "页面里有 <p class=\"note\"> 和 <p> 两段文字。只想让带 note 类的段落变红，应选哪个选择器？",
            "starter": "",
            "judge": {
                "mode": "choice",
                "options": ["p", ".note", "note", "#p"],
                "answer": 1,
            },
            "source": "MDN 技能测试：选择器（改编）",
            "source_url": "https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Core/Styling_basics/Test_your_skills/Selectors",
        },
        {
            "id": "curated-mdn-id-class",
            "pack_id": "html-css",
            "point_id": "m4s1p1",
            "task": "元素是 <h2 id=\"page-title\">。要选中这个唯一的标题，下面哪种写法正确？",
            "starter": "",
            "judge": {
                "mode": "choice",
                "options": [".page-title", "page-title", "#page-title", "h2.page-title"],
                "answer": 2,
            },
            "source": "MDN 技能测试：选择器（改编）",
            "source_url": "https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Core/Styling_basics/Test_your_skills/Selectors",
        },
    ],
    "html-css:m4s1p2": [
        {
            "id": "curated-mdn-font",
            "pack_id": "html-css",
            "point_id": "m4s1p2",
            "task": "给 class 为 bio 的段落设置字体：无衬线、20px、加粗。补全 CSS。",
            "starter": ".bio {\n  \n}\n",
            "judge": {
                "mode": "ai",
                "checklist": [
                    "选择器是 .bio，只作用于带 bio 类的元素",
                    "font-family 使用无衬线字体族",
                    "font-size 为 20px",
                    "font-weight 为加粗",
                ],
            },
            "source": "MDN CSS 字体练习思路（原创改编）",
            "source_url": "https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Core/Text_fundamentals/Fundamentals",
        },
    ],
    "html-css:m2s2p2": [
        {
            "id": "curated-mdn-image-alt",
            "pack_id": "html-css",
            "point_id": "m2s2p2",
            "task": "插入图片 landscape.png，并给替代文本写“山间湖泊”。补全这个 img 标签。",
            "starter": "<img \n>\n",
            "judge": {
                "mode": "ai",
                "checklist": [
                    "使用 img 标签",
                    "src 指向 landscape.png",
                    "alt 为山间湖泊，准确描述图片内容",
                ],
            },
            "source": "MDN 图片与替代文本练习思路（原创改编）",
            "source_url": "https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Core/Structuring_content/HTML_images",
        },
    ],
}


def for_point(pack_id: str, point_id: str) -> list[dict]:
    """返回副本，避免调用方修改共享静态数据。"""
    return [dict(x, judge=dict(x["judge"])) for x in CURATED.get(f"{pack_id}:{point_id}", [])]
