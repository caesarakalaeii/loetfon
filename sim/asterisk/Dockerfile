FROM alpine:3.25
RUN apk add --no-cache asterisk && mkdir /rec && chown asterisk /rec
CMD ["asterisk", "-f", "-U", "asterisk", "-vvv"]
