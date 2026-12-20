"""Browser tests: each one does what a real user would do."""

import uuid

import pytest
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

PASSWORD = "selenium-test-pass"
WAIT_SECONDS = 10


def page_replaced(old_page):
    """True once old_page is gone. Chrome reports a page that has just been
    replaced either as a stale element or, during the switch, as a node that
    "does not belong to the document"; both mean the new page has loaded."""

    def check(_browser):
        try:
            old_page.is_enabled()
            return False
        except WebDriverException:  # includes StaleElementReferenceException
            return True

    return check


def new_username():
    return f"user-{uuid.uuid4().hex[:10]}"


class Site:
    """The actions a user can take, so that the tests read like instructions."""

    def __init__(self, browser, url):
        self.browser = browser
        self.url = url

    def open(self, path):
        self.browser.get(self.url + path)

    def see(self, text):
        """Wait until the text is on the page."""
        WebDriverWait(self.browser, WAIT_SECONDS).until(
            EC.text_to_be_present_in_element((By.TAG_NAME, "main"), text),
            f"Expected to see: {text}",
        )

    def click(self, css):
        """Click something that loads a new page, and wait for that page."""
        old_page = self.browser.find_element(By.TAG_NAME, "html")
        self.browser.find_element(By.CSS_SELECTOR, css).click()
        WebDriverWait(self.browser, WAIT_SECONDS).until(page_replaced(old_page))

    def type(self, element_id, text):
        field = self.browser.find_element(By.ID, element_id)
        field.clear()
        field.send_keys(text)

    def submit_account(self, page, username, password=PASSWORD):
        self.open(page)
        self.type("username", username)
        self.type("password", password)
        self.click("#submit")

    def add_task(self, title):
        self.type("title", title)
        self.click("#add-task")

    def titles(self):
        return [e.text for e in self.browser.find_elements(By.CLASS_NAME, "task-title")]


@pytest.fixture
def site(browser, app_url):
    return Site(browser, app_url)


@pytest.fixture
def username(site):
    """Register a new user, who is then logged in."""
    name = new_username()
    site.submit_account("/register", name)
    site.see("You have no tasks")
    return name


def test_visitor_is_sent_to_login(site):
    site.open("/tasks")
    site.see("Log in")
    assert site.browser.current_url.endswith("/login")


def test_register_opens_empty_task_list(site, username):
    assert site.browser.find_element(By.ID, "current-user").text == username


def test_register_rejects_short_password(site):
    site.submit_account("/register", new_username(), "short")
    site.see("Use a password of at least 8 characters")


def test_register_rejects_taken_username(site, username):
    site.click("#logout")
    site.submit_account("/register", username)
    site.see("That username is taken")


def test_login_rejects_wrong_password(site, username):
    site.click("#logout")
    site.submit_account("/login", username, "wrong-password")
    site.see("Wrong username or password")


def test_tasks_are_still_there_after_logging_in_again(site, username):
    site.add_task("Prepare the demo")
    site.click("#logout")
    site.submit_account("/login", username)
    site.see("Prepare the demo")


def test_add_complete_reopen_and_delete_task(site, username):
    site.add_task("Buy milk")
    site.see("1 open, 0 done")
    site.click(".check")
    site.see("0 open, 1 done")
    site.click(".check")
    site.see("1 open, 0 done")
    site.click(".delete")
    site.see("You have no tasks")


def test_blank_task_is_rejected(site, username):
    site.add_task("   ")
    site.see("Enter a task")
    assert site.titles() == []


def test_users_see_only_their_own_tasks(site, username):
    site.add_task("Private task")
    site.click("#logout")
    site.submit_account("/register", new_username())
    site.see("You have no tasks")
    assert "Private task" not in site.titles()
