from worker.celery_client import client





# print("hello")




async def deliver_mail(
    authority_name,
    subject,
    body,
    receiver_emails: list[str],
    cc_emails: list[str] | None = None,
    bcc_emails: list[str] | None = None,
    body_type="html",
    priority_level: int = 3,
):
    client.send_task("send_email",
                    args=[authority_name, subject, body, receiver_emails, cc_emails, bcc_emails, body_type], priority = priority_level)

    print("✅ transaction Task 1 sent to CloudAMQP task is  == delever_mail")