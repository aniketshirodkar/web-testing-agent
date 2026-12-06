# Detail title past 255 shows Saving then a 400 with no inline error

On the detail page the title counter can pass 255/255 and the header shows Saving... The update then fails with 400 and no validation message. Saving... is not proof the value was stored or rejected; reload the record and check the request.
