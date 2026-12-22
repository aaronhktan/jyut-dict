"""Reviewed junctions and brush paths for AR PL UKai CN, in SVG coordinates.

Each row names the starts of the exposed contour arcs belonging to one
stroke, in perimeter order, followed by the pen trajectory in writing order.
The next marked vertex on the same contour ends an arc. All exterior curves
come from the supplied glyph, including those around counters.
"""

import math

import pathops


CUTS = {
    "㕭": [
        ([(167,598), (145,408)], [(80,373), (112,415), (146,641)]),
        ([(135,375), (259,526)], [(136,393), (276,353), (316,373), (282,540)]),
        ([(312,533), (162,558)], [(158,580), (272,549), (321,555)]),
        ([(523,268)], [(675,148), (713,178), (586,227), (418,284)]),
        ([(543,487), (604,437)], [(379,487), (441,493), (760,426), (858,442)]),
        ([(549,447), (574,255), (600,479), (578,581)],
         [(543,258), (589,296), (574,450), (552,568), (478,700), (306,851)]),
        ([(589,541)], [(582,554), (670,682), (801,812), (963,861)]),
    ],
    "乮": [
        ([(247,152)], [(395,62), (422,91), (252,170)]),
        ([(256,184), (386,320)], [(178,148), (227,180), (213,372), (390,302)]),
        ([(388,287)], [(375,188), (424,213), (407,354), (357,454), (280,522), (201,566)]),
        ([(610,141)], [(605,159), (803,131), (837,144), (818,280), (789,341), (695,315)]),
        ([(636,183)], [(551,144), (598,169), (587,512)]),
        ([(409,586)], [(199,619), (279,627), (538,583), (592,594), (423,712),
                       (327,814), (366,863), (549,901), (827,885), (900,864), (895,744)]),
    ],
    "乗": [
        ([(451,157)], [(591,47), (627,86), (493,128), (308,171)]),
        ([(486,283), (546,238)], [(208,303), (257,308), (730,232), (807,246)]),
        ([(348,457), (384,422), (530,402), (680,383), (619,428), (487,439)],
         [(132,458), (209,467), (801,390), (878,404)]),
        ([(341,428), (392,451)], [(308,345), (354,375), (388,540)]),
        ([(625,389), (665,426)], [(632,293), (670,330), (608,515)]),
        ([(441,584), (529,539)], [(184,584), (237,596), (748,536), (841,551)]),
        ([(484,249), (504,145), (540,277), (529,435), (527,596), (486,543), (487,408)],
         [(465,150), (518,189), (509,409), (493,958)]),
        ([(482,627)], [(470,589), (399,677), (267,790), (138,855)]),
        ([(544,577)], [(527,570), (684,743), (801,841), (949,872)]),
    ],
    "䆐": [
        ([(417,165), (489,112)], [(300,146), (370,151), (639,99), (672,108)]),
        ([(388,239), (456,193)], [(318,215), (377,221), (606,178), (645,185)]),
        ([(359,292), (426,253), (563,265)], [(226,288), (268,293), (699,229), (764,241)]),
        ([(374,260), (401,201), (425,124), (472,155), (443,230), (412,283)],
         [(428,32), (464,76), (406,232), (332,354), (201,479), (96,537)]),
        ([(596,263)], [(571,253), (695,343), (830,406), (963,420)]),
        ([(451,372)], [(532,296), (549,320), (362,388)]),
        ([(416,439), (519,392)], [(333,423), (369,430), (608,394), (673,406)]),
        ([(468,401), (495,359), (514,437)], [(468,365), (495,389), (491,580)]),
        ([(469,449)], [(449,430), (385,478), (276,523)]),
        ([(541,428)], [(517,424), (639,488), (763,503)]),
        ([(267,617), (313,588)], [(196,606), (235,607), (404,582), (432,583)]),
        ([(255,659), (302,631)], [(200,651), (257,649), (406,624), (425,629)]),
        ([(229,702), (281,675), (331,686)], [(163,695), (210,697), (457,661), (521,667)]),
        ([(242,680), (261,638), (270,596), (308,610), (294,652), (270,694)],
         [(266,540), (296,563), (267,677), (211,743), (113,806)]),
        ([(351,684)], [(341,680), (412,741), (515,773)]),
        ([(281,770)], [(319,727), (347,740), (214,779)]),
        ([(242,828), (320,800)], [(150,820), (188,826), (404,797), (425,802)]),
        ([(284,804), (306,763), (319,819)], [(291,763), (302,787), (300,939)]),
        ([(282,827)], [(271,821), (202,872), (105,917)]),
        ([(359,839)], [(366,841), (445,879), (481,907)]),
        ([(688,617), (734,588)], [(615,607), (663,606), (823,582), (848,583)]),
        ([(676,659), (724,631)], [(621,651), (679,649), (827,624), (847,629)]),
        ([(651,702), (703,675), (753,686)], [(582,695), (631,697), (875,661), (940,668)]),
        ([(663,680), (682,638), (692,596), (729,610), (715,652), (692,694)],
         [(687,540), (717,563), (689,677), (632,743), (534,806)]),
        ([(772,684)], [(762,680), (845,746), (989,782)]),
        ([(703,770)], [(740,727), (768,740), (635,779)]),
        ([(663,828), (742,800)], [(571,820), (609,826), (825,797), (846,802)]),
        ([(706,804), (727,763), (741,819)], [(712,763), (723,787), (721,939)]),
        ([(704,827)], [(692,821), (623,872), (526,917)]),
        ([(780,839)], [(787,841), (866,879), (902,907)]),
    ],
    "䶉": [
        ([(167,241)], [(251,84), (282,110), (215,195), (169,242)]),
        ([(221,457), (176,247), (202,357)], [(128,243), (159,272), (207,463)]),
        ([(196,334)], [(190,349), (260,325), (279,325)]),
        ([(428,298), (400,408)], [(322,201), (454,191), (486,213), (422,437)]),
        ([(422,328)], [(332,318), (394,315), (436,310)]),
        ([(219,431), (396,433)], [(222,443), (371,420), (396,422)]),
        ([(141,766)], [(110,525), (133,555), (111,831), (136,826), (236,746)]),
        ([(242,579)], [(197,537), (244,570)]),
        ([(244,663)], [(187,636), (233,669)]),
        ([(319,539)], [(268,488), (298,532), (282,834), (305,830), (400,739)]),
        ([(321,528)], [(312,530), (379,568)]),
        ([(324,620)], [(326,625), (378,664)]),
        ([(409,469)], [(410,476), (451,521), (464,691), (526,798), (667,867),
                       (812,883), (905,857), (946,841), (929,698)]),
        ([(584,225)], [(659,110), (684,136), (586,233)]),
        ([(684,324), (594,240)], [(547,213), (576,263), (571,408), (685,315)]),
        ([(676,312)], [(665,273), (710,335)]),
        ([(760,243)], [(707,231), (896,200), (918,215), (860,387), (840,401), (794,370)]),
        ([(789,236)], [(773,233), (784,265), (752,342), (687,443)]),
        ([(626,723), (608,532)], [(556,497), (579,535), (609,741)]),
        ([(598,502), (823,685), (684,520)], [(585,518), (835,480), (879,506), (828,751)]),
        ([(698,620), (741,575)], [(640,609), (773,588), (797,594)]),
        ([(696,586), (719,514), (739,612), (701,684)], [(701,521), (719,544), (719,678)]),
        ([(794,706), (626,698), (737,676)], [(630,711), (756,691), (790,698)]),
    ],
    "䴴": [
        ([(328,247), (376,191)], [(209,232), (264,233), (459,193), (484,200)]),
        ([(326,206), (374,237), (365,418), (363,457), (324,395)],
         [(302,59), (352,93), (343,335), (341,519)]),
        ([(198,404)], [(200,305), (216,331), (172,411), (94,476)]),
        ([(211,386)], [(198,389), (254,436)]),
        ([(367,410), (447,371)], [(454,271), (474,296), (434,360), (362,415)]),
        ([(463,353)], [(449,358), (519,410)]),
        ([(319,476)], [(340,392), (285,474), (188,546), (68,610)]),
        ([(365,432)], [(354,439), (453,507)]),
        ([(292,613)], [(284,532), (302,557), (252,623), (108,736)]),
        ([(314,594), (357,743), (344,689)], [(301,608), (416,585), (438,607),
                                             (342,741), (242,815), (105,882)]),
        ([(319,718), (389,707)], [(248,689), (337,710), (410,770), (456,829)]),
        ([(632,584), (684,375)], [(612,100), (663,140), (652,591)]),
        ([(684,341)], [(669,359), (832,322), (867,326)]),
        ([(590,815), (564,630)], [(505,592), (535,635), (574,851)]),
        ([(553,594), (676,575), (787,745)], [(546,610), (811,563), (869,593), (811,763)]),
        ([(840,753), (586,778)], [(569,801), (806,763), (851,775)]),
    ],
}


# At a three-way join the cap must reach across both adjoining strokes.
# These control points extend the diagonal ends into the crossing. A None
# entry uses the straight chord; any tiny uncovered corner is returned to its
# nearest stroke after all reviewed paths are built.
CAPS = {
    "乗": {(482,627): ((510,553), (494,551)), (544,577): ((513,559), (510,561))},
    "䆐": {(469,449): None, (541,428): None, (704,827): None, (282,827): None},
}


# Extra perimeter splits for fused strokes whose shared counter curves carry a
# small corner from the adjoining stroke. Keys are body bounds, then extra
# contour vertices, then (start, end) -> 1-based stroke owner for the split arc.
PERIMETER_SPLITS = {
    "㕓": [((383, 184, 818, 597), [(640, 357)],
            {((640.0, 357.0), (686.0, 359.0)): 4})],
}


# Reviewed grouping for component layouts where one connected ink region
# carries two logical strokes while the sibling region carries one.
BODY_GROUPS = {
    "㯴": [((346, 76, 613, 263), [6]), ((661, 16, 904, 272), [5, 7])],
    # 嶴's top 米 sits inside a counter of 冂 as a small island. Box matching
    # let that island claim six guides while the fused body kept two, leaving
    # four strokes as specks. Assign each body the guides whose registered
    # regions actually lie on it; the cut itself is still automatic.
    "嶴": [((268, 42, 755, 511), [1, 2, 3, 4, 6, 7, 10, 11]),
          ((114, 473, 962, 789), [12, 15]),
          ((270, 624, 730, 941), [13, 14]),
          ((533, 393, 627, 476), [9]),
          ((546, 233, 635, 312), [5]),
          ((374, 285, 440, 339), [8])],
}


# Reviewed brush paths for the fused fish-and-一 body of 鰴. The generic
# component guides fold the fish counters into the wrong stroke; these paths
# still only guide ownership because every outline comes from the font glyph.
BODY_MEDIANS = {
    ("鰴", (288, 354, 592, 792)): [
        [[323, 430], [332, 456], [431, 419], [580, 379], [578, 420]],
        [[416, 390], [431, 403], [434, 420], [421, 445], [369, 511], [338, 541], [314, 560]],
        [[404, 496], [471, 485], [484, 487], [507, 494], [442, 577], [422, 594]],
        [[302, 608], [320, 629], [324, 636], [358, 778]],
        [[353, 610], [359, 618], [493, 591], [526, 598], [541, 621],
         [512, 733], [505, 750], [494, 754]],
        [[357, 657], [461, 670], [485, 672]],
        [[409, 621], [425, 629], [428, 728], [425, 737], [417, 742]],
        [[371, 768], [383, 761], [482, 740]],
    ],
    # The bottom 撇 of 身 starts with a small head to the right of the
    # vertical. Include it in the guide so ownership does not bleed into 竖.
    ("䠷", (50, 73, 427, 939)): [
        [[304, 85], [333, 115], [244, 259]],
        [[184, 266], [204, 286], [210, 301], [212, 517], [207, 548], [197, 559]],
        [[261, 265], [284, 269], [292, 268], [344, 249], [360, 254], [381, 278],
         [378, 648], [367, 846], [350, 876], [309, 860], [262, 831]],
        [[236, 399], [259, 382], [281, 376], [327, 375]],
        [[237, 479], [247, 469], [271, 461], [296, 455], [331, 457]],
        [[63, 607], [73, 615], [111, 622], [331, 548]],
        [[405, 530], [358, 555], [348, 570], [333, 613], [318, 635],
         [249, 716], [153, 803], [84, 844]],
    ],
    # The component guide shortens the three inner bars of 目 and folds
    # their left ends into the vertical; these centerlines follow the glyph.
    ("㪫", (30, 418, 545, 909)): [
        [[316, 482], [329, 484], [253, 582], [230, 614], [160, 658], [98, 707], [46, 733]],
        [[319, 512], [323, 510], [326, 491], [326, 491], [417, 587], [467, 626],
         [460, 619], [516, 558]],
        [[219, 641], [231, 643], [235, 669], [236, 786], [232, 850], [247, 859]],
        [[249, 626], [260, 629], [354, 606], [367, 613], [372, 600], [363, 762],
         [376, 864], [372, 854]],
        [[280, 703], [300, 697], [332, 688], [364, 683], [384, 685]],
        [[283, 777], [303, 772], [337, 766], [371, 762], [391, 764]],
        [[283, 862], [307, 859], [346, 855], [386, 852], [409, 852]],
    ],
    # The component guide stops the middle horizontal at the 彐 spine; extend
    # it through the right arm so the vertical does not take that arm.
    ("䎚", (477, 67, 992, 705)): [
        [[767, 195], [758, 200], [879, 172], [925, 169]],
        [[775, 281], [761, 283], [874, 261], [890, 265]],
        [[759, 375], [767, 375], [905, 349], [936, 350], [957, 356]],
        [[789, 79], [811, 99], [825, 117], [818, 238], [791, 442]],
        [[580, 523], [570, 524], [699, 497], [818, 467], [830, 475], [845, 493],
         [818, 605], [800, 612]],
        [[528, 606], [579, 610], [732, 575], [811, 560], [890, 550], [965, 556]],
        [[589, 689], [564, 688], [787, 645], [824, 643], [845, 650]],
    ],
}


def reviewed_body_groups(char):
    rows = BODY_GROUPS.get(char)
    if not rows:
        return None
    return {key: [stroke - 1 for stroke in strokes] for key, strokes in rows}


def reviewed_perimeter(char, body):
    rows = PERIMETER_SPLITS.get(char)
    if not rows:
        return [], {}
    key = tuple(int(round(v)) for v in body.bounds)
    for bounds, marks, owners in rows:
        if bounds == key:
            return [(float(x), float(y)) for x, y in marks], owners
    return [], {}


def reviewed_body_medians(char, body):
    key = (char, tuple(int(round(v)) for v in body.bounds))
    rows = BODY_MEDIANS.get(key)
    return [list(points) for points in rows] if rows else None


def reviewed_cuts(char, glyph, arcs):
    """Return None for a different font or revision with other vertices."""
    rows = CUTS.get(char)
    if not rows:
        return None
    marks = {pt for starts, _ in rows for pt in starts}
    pieces = {}
    for contour in glyph.contours:
        parts = list(arcs(contour, marks))
        if not parts:
            return None
        pieces.update(parts)
    if pieces.keys() != marks:
        return None
    result = []
    for starts, median in rows:
        path = join_arcs(pieces, starts, CAPS.get(char, {}))
        if pathops.op(path, glyph, pathops.PathOp.DIFFERENCE).area > .001:
            path = pathops.op(path, glyph, pathops.PathOp.INTERSECTION)
        result.append((path, median))
    from strokes import ink_regions, union
    covered = union([path for path, _ in result])
    missing = pathops.op(glyph, covered, pathops.PathOp.DIFFERENCE)
    if missing.area > .05:
        if missing.area > min(.01 * glyph.area, 2000):
            return None
        for piece in ink_regions(missing) or [missing]:
            points = piece.points
            centroid = (sum(point[0] for point in points) / len(points),
                        sum(point[1] for point in points) / len(points))

            def median_distance(item):
                best = math.inf
                for a, b in zip(item[1], item[1][1:]):
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    span = dx * dx + dy * dy
                    along = 0 if not span else max(0, min(
                        1, ((centroid[0] - a[0]) * dx + (centroid[1] - a[1]) * dy) / span))
                    best = min(best, math.hypot(centroid[0] - a[0] - along * dx,
                                                centroid[1] - a[1] - along * dy))
                return best

            for owner in sorted(range(len(result)), key=lambda i: median_distance(result[i])):
                joined = pathops.op(result[owner][0], piece, pathops.PathOp.UNION)
                if joined.area and len(list(joined.contours)) == 1:
                    result[owner] = (joined, result[owner][1])
                    break
            else:
                return None
        covered = union([path for path, _ in result])
        difference = pathops.op(glyph, covered, pathops.PathOp.XOR)
        if difference.area > .001 * glyph.area or difference.area > .05:
            return None
    return result


def join_arcs(pieces, starts, caps):
    """Bridge crossings and round terminating strokes inside the junction."""
    path = pathops.Path()
    pen = path.getPen()
    pen.moveTo(starts[0])
    for start, following in zip(starts, starts[1:] + starts[:1]):
        for edge in pieces[start]:
            (pen.lineTo, pen.qCurveTo, pen.curveTo)[len(edge)-1](*edge)
        end = pieces[start][-1][-1]
        if end == following:
            continue
        if following in caps:
            controls = caps[following]
            if controls is None:
                pen.lineTo(following)
            else:
                pen.curveTo(*controls, following)
        elif len(starts) == 1:
            x, y = end
            u, v = following
            pen.qCurveTo(((x+u)/2 + .4*(v-y), (y+v)/2 - .4*(u-x)), following)
        else:
            pen.lineTo(following)
    pen.closePath()
    return path
