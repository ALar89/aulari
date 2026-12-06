"""Announcements, submissions and grades (RF16-RF18), without any interface.

All calls are read-only and whitelisted in moodle_client. Grades, names and
comments are personal data: they are returned to the interface, never
logged and never written to disk (except the 'seen' announcement ids).
"""

from dataclasses import dataclass

from aulari.calendar_export import CalendarEvent, plain_text
from aulari.moodle_client import InvalidTokenError, MoodleClient, MoodleError, array_param
from aulari.registry import Registry

NEWS_FORUM_TYPE = "news"
STATUS_SUBMITTED = "submitted"
STATUS_ERROR = "error"
# A quiz in the submissions list: Moodle's attempts are not read (the user
# may try again for a better grade), so only the user marks it as done.
STATUS_QUIZ = "quiz"
QUIZ_MODULE = "quiz"
QUIZ_CLOSE = "close"
# A VPL activity (Virtual Programming Lab, as on Caronte): its web services are
# not in the mobile app's service, so it is also done only when the user marks it.
STATUS_VPL = "vpl"
VPL_MODULE = "vpl"
VPL_DUE = "duedate"
# Activities taken from the calendar: module -> (event type of the deadline, status).
CALENDAR_ACTIVITIES = {
    QUIZ_MODULE: (QUIZ_CLOSE, STATUS_QUIZ),
    VPL_MODULE: (VPL_DUE, STATUS_VPL),
}
NO_VALUE = "—"


@dataclass(frozen=True)
class Announcement:
    """A new announcement of a news forum (RF16)."""

    course_alias: str
    subject: str
    message: str
    time: int


@dataclass(frozen=True)
class AnnouncementRow:
    """An announcement as listed in the window: never its text (RF16)."""

    discussion_id: int
    course_alias: str
    subject: str
    time: int
    url: str
    read: bool = False


@dataclass(frozen=True)
class SubmissionRow:
    """One assignment and the state of the user's submission (RF17)."""

    course_alias: str
    name: str
    duedate: int
    status: str
    grade: str
    has_comments: bool
    assignment_id: int = 0
    done: bool = False  # marked as done in Aulari only; Moodle never hears of it
    quiz_id: int = 0  # set instead of assignment_id for a quiz
    vpl_id: int = 0  # set instead of assignment_id for a VPL activity


@dataclass(frozen=True)
class CourseGrade:
    """The overall grade of one course (RF18)."""

    course_id: int
    course_name: str
    grade: str


@dataclass(frozen=True)
class GradeItem:
    """One line of the grade report of a course (RF18)."""

    name: str
    grade: str
    grade_range: str
    percentage: str
    is_course_total: bool = False  # the course total, which has no name in Moodle


def _text(value: object) -> str:
    """Return a displayable value, or a dash when it is empty.

    Moodle formats some values as HTML ('0,00&ndash;10,00'): entities are
    decoded and tags removed.
    """
    result = plain_text(str(value)) if value is not None else ""
    if not result:
        result = NO_VALUE
    return result


def _discussion_id(discussion: dict) -> int:
    """Return the discussion id ('id' is the id of its first post)."""
    result = int(discussion.get("discussion") or discussion["id"])
    return result


def _announcement_time(announcement: Announcement) -> int:
    """Sort key: newest first when used with reverse=True."""
    result = announcement.time
    return result


def new_announcements(
    client: MoodleClient, registry: Registry, site_id: int, aliases: dict[int, str]
) -> list[Announcement]:
    """Return announcements not seen before in the news forums of the courses.

    The first time a forum is checked, its current announcements are only
    remembered as seen, so that old ones do not appear as new.

    Raises: MoodleError, requests.RequestException.
    """
    result = []
    if aliases:
        forums = client.call(
            "mod_forum_get_forums_by_courses", array_param("courseids", sorted(aliases))
        )
        news_forums = [forum for forum in forums if forum.get("type") == NEWS_FORUM_TYPE]
        for forum in news_forums:
            data = client.call("mod_forum_get_forum_discussions", {"forumid": forum["id"]})
            discussions = data.get("discussions", [])
            ids = [_discussion_id(discussion) for discussion in discussions]
            if registry.forum_checked(site_id, int(forum["id"])):
                seen = registry.seen_discussions(site_id, ids)
                alias = aliases.get(int(forum.get("course", 0)), "")
                result.extend(
                    [
                        Announcement(
                            alias,
                            _text(discussion.get("subject") or discussion.get("name")),
                            plain_text(str(discussion.get("message") or "")),
                            int(discussion.get("timemodified") or 0),
                        )
                        for discussion in discussions
                        if _discussion_id(discussion) not in seen
                    ]
                )
            registry.mark_discussions_seen(site_id, int(forum["id"]), ids)
    result.sort(key=_announcement_time, reverse=True)
    return result


def discussion_url(site_url: str, discussion_id: int) -> str:
    """Return the address of a forum discussion on the campus."""
    result = f"{site_url.rstrip('/')}/mod/forum/discuss.php?d={discussion_id}"
    return result


def grade_report_url(site_url: str, course_id: int) -> str:
    """Return the address of the user's grade report of a course on the campus."""
    result = f"{site_url.rstrip('/')}/grade/report/user/index.php?id={course_id}"
    return result


def _announcement_row_time(row: AnnouncementRow) -> int:
    """Sort key: newest first when used with reverse=True."""
    result = row.time
    return result


def announcement_rows(
    client: MoodleClient, site_url: str, aliases: dict[int, str]
) -> list[AnnouncementRow]:
    """Return the announcements of the news forums of the courses, newest first.

    Only the subject, course, date and address are kept: the text is left out
    (RF16). Nothing is stored; the caller adds the read flags.

    Raises: MoodleError, requests.RequestException.
    """
    result = []
    if aliases:
        forums = client.call(
            "mod_forum_get_forums_by_courses", array_param("courseids", sorted(aliases))
        )
        news_forums = [forum for forum in forums if forum.get("type") == NEWS_FORUM_TYPE]
        for forum in news_forums:
            data = client.call("mod_forum_get_forum_discussions", {"forumid": forum["id"]})
            alias = aliases.get(int(forum.get("course", 0)), "")
            for discussion in data.get("discussions", []):
                discussion_id = _discussion_id(discussion)
                result.append(
                    AnnouncementRow(
                        discussion_id,
                        alias,
                        _text(discussion.get("subject") or discussion.get("name")),
                        int(discussion.get("created") or discussion.get("timemodified") or 0),
                        discussion_url(site_url, discussion_id),
                    )
                )
    result.sort(key=_announcement_row_time, reverse=True)
    return result


def _submission_row(client: MoodleClient, alias: str, assignment: dict) -> SubmissionRow:
    """Return the row of one assignment; one failing call gives an 'error' row.

    Raises: InvalidTokenError, requests.RequestException.
    """
    status = STATUS_ERROR
    grade = NO_VALUE
    has_comments = False
    try:
        data = client.call("mod_assign_get_submission_status", {"assignid": assignment["id"]})
        submission = (data.get("lastattempt") or {}).get("submission") or {}
        feedback = data.get("feedback") or {}
        status = str(submission.get("status") or "new")
        # gradefordisplay is HTML ('9,83&nbsp;/&nbsp;10,00'): keep only the text.
        grade = _text(plain_text(str(feedback.get("gradefordisplay") or "")))
        has_comments = bool(feedback.get("plugins"))
    except InvalidTokenError:
        raise
    except MoodleError:
        status = STATUS_ERROR
    result = SubmissionRow(
        alias,
        _text(assignment.get("name")),
        int(assignment.get("duedate") or 0),
        status,
        grade,
        has_comments,
        int(assignment["id"]),
    )
    return result


def submissions(client: MoodleClient, aliases: dict[int, str]) -> list[SubmissionRow]:
    """Return one row per assignment of the courses, sorted by due date (RF17).

    Raises: MoodleError, requests.RequestException.
    """
    result = []
    if aliases:
        data = client.call("mod_assign_get_assignments", array_param("courseids", sorted(aliases)))
        for course in data.get("courses", []):
            alias = aliases.get(int(course.get("id", 0)), "")
            for assignment in course.get("assignments", []):
                result.append(_submission_row(client, alias, assignment))
    result.sort(key=row_due)
    return result


def submission_status(client: MoodleClient, assignment_id: int) -> str:
    """Return the state of the user's submission ('new', 'submitted'...), or 'error'.

    Raises: InvalidTokenError, requests.RequestException.
    """
    result = STATUS_ERROR
    try:
        data = client.call("mod_assign_get_submission_status", {"assignid": assignment_id})
        submission = (data.get("lastattempt") or {}).get("submission") or {}
        result = str(submission.get("status") or "new")
    except InvalidTokenError:
        raise
    except MoodleError:
        result = STATUS_ERROR
    return result


def calendar_rows(
    events: list[CalendarEvent], aliases: dict[int, str], module: str
) -> list[SubmissionRow]:
    """Return one row per activity of a module of CALENDAR_ACTIVITIES, by due date.

    Only activities with an event in the calendar window are known (no
    function of the module is called). The due date is the time of the
    deadline event (a quiz's closing time, a VPL's due date), or 0 if
    there is none; the name comes from the deadline event when there is one.
    """
    deadline_type, status = CALENDAR_ACTIVITIES[module]
    by_activity: dict[int, CalendarEvent] = {}
    for event in events:
        if event.modulename == module and event.instance:
            known = by_activity.get(event.instance)
            if known is None or event.eventtype == deadline_type:
                by_activity[event.instance] = event
    result = [
        _calendar_row(event, aliases, deadline_type, status) for event in by_activity.values()
    ]
    result.sort(key=row_due)
    return result


def _calendar_row(
    event: CalendarEvent, aliases: dict[int, str], deadline_type: str, status: str
) -> SubmissionRow:
    """Return the submissions row of a quiz or VPL activity from its calendar event."""
    quiz_id = event.instance if event.modulename == QUIZ_MODULE else 0
    vpl_id = event.instance if event.modulename == VPL_MODULE else 0
    result = SubmissionRow(
        aliases.get(event.course_id, ""),
        event.name,
        event.timestart if event.eventtype == deadline_type else 0,
        status,
        NO_VALUE,
        False,
        quiz_id=quiz_id,
        vpl_id=vpl_id,
    )
    return result


def row_due(row: SubmissionRow) -> tuple[int, str]:
    """Sort key: due date (no date last), then name."""
    result = (row.duedate or 2**62, row.name)
    return result


def course_grades(client: MoodleClient, user_id: int, names: dict[int, str]) -> list[CourseGrade]:
    """Return the overall grade of every course in the grade overview (RF18).

    Raises: MoodleError, requests.RequestException.
    """
    data = client.call("gradereport_overview_get_course_grades", {"userid": user_id})
    result = [
        CourseGrade(
            int(grade.get("courseid", 0)),
            names.get(int(grade.get("courseid", 0)), str(grade.get("courseid"))),
            _text(grade.get("grade")),
        )
        for grade in data.get("grades", [])
    ]
    return result


def grade_items(client: MoodleClient, course_id: int, user_id: int) -> list[GradeItem]:
    """Return the grade report lines of one course (RF18).

    Raises: MoodleError, requests.RequestException.
    """
    data = client.call(
        "gradereport_user_get_grade_items", {"courseid": course_id, "userid": user_id}
    )
    users = data.get("usergrades", [])
    items = users[0].get("gradeitems", []) if users else []
    result = [_grade_item(item) for item in items]
    return result


def _grade_item(item: dict) -> GradeItem:
    """Return one line of the grade report from a Moodle grade item."""
    is_total = item.get("itemtype") == "course"
    name = item.get("itemname")
    if not name and not is_total:
        name = item.get("itemtype")
    result = GradeItem(
        _text(name),
        _text(item.get("gradeformatted")),
        _text(item.get("rangeformatted")),
        _text(item.get("percentageformatted")),
        is_total,
    )
    return result
