from flask import Flask
from flask_admin import Admin
from flask_admin.contrib.rediscli import RedisCli
from flask_admin.form import SecureForm
from redis import Redis
from testcontainers.community.redis import RedisContainer

app = Flask(__name__)
app.config["SECRET_KEY"] = "secret"
admin = Admin(app, name="Example: RedisCLI")


@app.route("/")
def index():
    return '<a href="/admin/">Click me to get to Admin!</a>'


if __name__ == "__main__":
    with RedisContainer("redis:7-alpine") as redis_container:
        redis_client = redis_container.get_client()
        admin.add_view(
            RedisCli(
                Redis(
                    host=redis_container.get_container_host_ip(),
                    port=redis_container.get_exposed_port(redis_container.port),
                    password=redis_container.password,
                ),
                form_base_class=SecureForm,  # enable CSRF protection
            )
        )

        app.run(debug=True)
